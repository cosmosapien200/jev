"""JEV as an MCP server: lets a big model (Claude, etc.) drive a browser with a few
coarse tool calls instead of one tool call per click.

Tools
  jev_open(url)                         -> compact page summary
  jev_observe(focus?, max_elements?)    -> compact snapshot (role/name/context lines)
  jev_act(actions, expect?)             -> run a batch of semantic actions; local model repairs misses
  jev_task(goal, expect?, max_steps?)   -> delegate a whole bounded task to the local model
  jev_confirm()                         -> re-run the action that the irreversible-action guard blocked

Run:  uv run python -m jev.mcp_server        (stdio)
Needs an executor model server, e.g.  uv run python -m jev.serve_model qwen3.5-4b   (port 8190)
Env:  JEV_LLM (llamacpp | llamacpp:<url> | ollama:<model>), JEV_HEADLESS=0 to watch the browser,
      JEV_GUARD=block|allow (default block: send/delete/pay need jev_confirm)
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from playwright.async_api import async_playwright

from .engine import Engine
from .llm import make_llm
from .observer import instrument
from .skills import SkillCache

mcp = MCPServer("jev", instructions=(
    "Browser execution layer. Prefer ONE jev_act call with a whole batch of semantic actions "
    "(targets like 'button \"Send\" near \"Bob\"') over many single clicks; use jev_task to delegate "
    "a bounded goal to the local executor model; use jev_observe only when you do not know the page."))
_S: dict = {}


async def _engine() -> Engine:
    if "engine" not in _S:
        pw = await async_playwright().start()
        browser = await pw.chromium.launch(headless=os.environ.get("JEV_HEADLESS", "1") != "0")
        ctx = await browser.new_context(viewport={"width": 1280, "height": 900})
        await instrument(ctx)
        page = await ctx.new_page()
        llm = make_llm(os.environ.get("JEV_LLM", "llamacpp"))
        skills = SkillCache(Path(os.environ.get("JEV_SKILLS", Path.home() / ".cache" / "jev_skills.json")))
        _S.update(pw=pw, browser=browser, page=page, llm=llm,
                  engine=Engine(page, llm, skills=skills, guard=os.environ.get("JEV_GUARD", "block")))
    return _S["engine"]


def _report(rep, eng: Engine, page_view: bool = True) -> str:
    out = {k: v for k, v in rep.summary().items()
           if k in ("status", "reason", "ms", "llm_calls", "actions", "used_cache", "final_url")}
    return json.dumps(out, indent=1)


@mcp.tool()
async def jev_open(url: str) -> str:
    """Navigate the browser to a URL and return a compact snapshot of interactive elements."""
    eng = await _engine()
    await eng.page.goto(url, wait_until="domcontentloaded")
    await eng.ex.settle()
    return await eng.snapshot_text(max_elements=80)


@mcp.tool()
async def jev_observe(focus: str = "", max_elements: int = 80) -> str:
    """Compact snapshot: one line per interactive element: [id] role "name" (state) <context>.
    `focus` (e.g. the task text) keeps only the most relevant elements."""
    eng = await _engine()
    return await eng.snapshot_text(focus or None, max_elements)


@mcp.tool()
async def jev_act(actions: list[dict], expect: dict | None = None) -> str:
    """Execute a whole batch of browser actions in ONE call.
    Each action: {"op": click|fill|type|press|select|check|uncheck|hover|scroll|navigate|wait|wait_for,
                  "target": 'button "Send" near "Bob"'  (role + quoted accessible name, optional near-context)
                  or "id": "e12" (from jev_observe), "value": "..."}.
    Targets are resolved by accessible role/name; elements that appear later (after a click or page load)
    are waited for. Unresolvable/ambiguous targets are repaired by the local model.
    expect: {"text": "...", "not_text": "...", "url": "..."} postcondition checked at the end."""
    eng = await _engine()
    rep = await eng.run_actions(actions, expect)
    # remember only the blocked remainder, so confirming never repeats completed steps
    _S["pending"] = ("act", rep.pending, expect) if rep.status == "needs_confirmation" else None
    return _report(rep, eng)


@mcp.tool()
async def jev_task(goal: str, expect: dict | None = None, max_steps: int = 8) -> str:
    """Delegate a bounded browser task on the current page to the local executor model
    (e.g. 'Fill the signup form with first name "Priya" ... and submit'). Put concrete values in
    double quotes so successful runs become reusable cached skills. Returns status, executed actions."""
    eng = await _engine()
    rep = await eng.run_task(goal, expect, max_steps)
    _S["pending"] = ("task", goal, expect, max_steps) if rep.status == "needs_confirmation" else None
    return _report(rep, eng)


@mcp.tool()
async def jev_confirm() -> str:
    """Approve and run the irreversible action (send/delete/pay...) that the guard blocked last."""
    eng = await _engine()
    pending = _S.pop("pending", None)
    if not pending:
        return "nothing to confirm"
    eng.ex.guard = "allow"
    try:
        if pending[0] == "task":
            rep = await eng.run_task(pending[1], pending[2], pending[3], use_cache=False)
        else:
            rep = await eng.run_actions(pending[1], pending[2])
    finally:
        eng.ex.guard = os.environ.get("JEV_GUARD", "block")
    return _report(rep, eng)


def main():
    mcp.run()


if __name__ == "__main__":
    main()
