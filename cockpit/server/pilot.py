"""Mission runner: Direct (cockpit -> jev_task), Captain (frontier model + JEV MCP) and
JEV OFF (frontier model + a Playwright-MCP-style browser server, one tool call per click).

Everything it learns along the way is emitted on the bus, so the UI (and the recording) can show it.
"""
from __future__ import annotations

import asyncio
import re
import json
import os
import time
from pathlib import Path

import httpx

from . import demo_apps
from .bus import BUS
from .mcp_proc import McpProc
from .report_parse import parse_act_report, parse_task_report
from .skills_view import SkillsView
from .keys import POOL, keys_for

PROVIDERS = {
    "groq": {"base": "https://api.groq.com/openai/v1", "env": "GROQ_API_KEY", "model": "openai/gpt-oss-120b",
             "label": "gpt-oss-120b (Groq)", "usd_in": 0.15, "usd_out": 0.60},
    "gemini": {"base": "https://generativelanguage.googleapis.com/v1beta/openai", "env": "GEMINI_API_KEY",
               "model": os.environ.get("COCKPIT_GEMINI_MODEL", "gemini-3.8-flash"), "label": "Gemini Flash",
               "usd_in": 0.30, "usd_out": 2.50},
    # free-tier fallbacks: each model has its own daily quota on the same keys
    "groq20": {"base": "https://api.groq.com/openai/v1", "env": "GROQ_API_KEY", "model": "openai/gpt-oss-20b",
               "label": "gpt-oss-20b (Groq)", "usd_in": 0.075, "usd_out": 0.30},
    "gemma": {"base": "https://generativelanguage.googleapis.com/v1beta/openai", "env": "GEMINI_API_KEY",
              "model": "gemma-4-31b-it", "label": "Gemma 4 31B (Google AI)", "usd_in": 0.0, "usd_out": 0.0},
    # no key needed: the same llama-server, used as a stand-in captain (plumbing tests, offline demos)
    "local": {"base": os.environ.get("COCKPIT_LLAMA_URL", "http://127.0.0.1:8190").rstrip("/") + "/v1", "env": None,
              "model": "jev", "label": "Local Qwen3.5-4B (no API)", "usd_in": 0.0, "usd_out": 0.0,
              "extra": {"chat_template_kwargs": {"enable_thinking": False}}},
}

def _retry_seconds(text: str) -> float:
    """'try again in 4m26.9s' (Groq) or '"retryDelay": "44190s"' (Google) -> seconds; 1 h when unknown."""
    m = re.search(r"try again in (?:(\d+)h)?(?:(\d+)m)?(?:([\d.]+)s)?", text)
    if m and any(m.groups()):
        h, mi, se = (float(x) if x else 0.0 for x in m.groups())
        return h * 3600 + mi * 60 + se
    m = re.search(r'retryDelay"?\s*:\s*"(\d+)s', text)
    return float(m.group(1)) if m else 3600.0


def _is_daily(text: str) -> bool:
    low = text.lower()
    return "per day" in low or "perday" in low or "tokens per day" in low or "requests per day" in low


def provider_status(key: str) -> dict:
    """Ready when at least one of the provider's keys is usable now (several keys rotate: see keys.py)."""
    p = PROVIDERS[key]
    if not p["env"]:
        return {"label": p["label"], "model": p["model"], "ready": True, "note": "", "keys": 0, "keys_ready": 0}
    st = POOL.status(p["env"], p["model"])
    back = max(1, round(st["back_in_s"] / 60))
    note = ("no key" if not st["total"] else
            f"daily quota used up on all {st['total']} keys, back in ~{back} min" if st["out_today"] == st["total"] else
            f"all {st['total']} keys busy, back in ~{st['back_in_s']} s" if not st["ready"] else
            f"{st['ready']}/{st['total']} keys ready" if st["total"] > 1 else "")
    return {"label": p["label"], "model": p["model"], "ready": st["out_today"] < st["total"], "note": note,
            "keys": st["total"], "keys_ready": st["ready"]}


def guard_category(head: str) -> str:
    """'payment: ask the user' (from 'STATUS: needs_confirmation (payment: ask the user)') -> 'payment'."""
    m = re.match(r"\s*([a-z][a-z _-]{1,30}):", head or "", re.I)
    return m.group(1).strip().lower() if m else ""


async def probe_quotas(keys=("groq", "groq20")) -> None:
    """One 1-token request per key and model, so a spent daily quota (or a bad key) is known before a judge's
    first flight. Gemini Flash is not probed: its free tier allows only 20 requests a day."""
    async with httpx.AsyncClient(timeout=15) as c:
        for k in keys:
            p = PROVIDERS[k]
            for key in keys_for(p["env"]):
                try:
                    r = await c.post(p["base"] + "/chat/completions", headers={"Authorization": f"Bearer {key}"},
                                     json={"model": p["model"], "messages": [{"role": "user", "content": "ok"}], "max_tokens": 1})
                except httpx.HTTPError:
                    continue
                if r.status_code in (401, 403) or (r.status_code == 429 and _is_daily(r.text)):
                    POOL.refused(key, p["model"], r.status_code, _retry_seconds(r.text), daily=r.status_code == 429)


CAPTAIN_SYSTEM = """You are a browser agent. You control a real web browser through the tools you are given.
Complete the user's task on the live website. Do not guess facts: read them from the page.
When the task is complete, reply WITHOUT calling a tool, starting with "FINAL:" followed by a one-line summary.
If the task turns out to be impossible, reply "FINAL: failed - <why>"."""

CAPTAIN_JEV_HINT = """
Delegation: after opening the start URL, hand a routine chore (forms, messages, table edits, settings,
shopping) to jev_task in ONE call, using the user's task text exactly as written (keep the double quotes
around values) and an `expect` with the success text if the user gave one. Check the returned STATUS and
EVIDENCE; only fall back to jev_act if jev_task did not finish. If STATUS is needs_confirmation, call
jev_confirm: the cockpit has already asked the human."""

SKIP_TOOLS = {"browser_take_screenshot", "jev_screenshot"}


def fill(tpl: str, values: list[str]) -> str:
    for i, v in enumerate(values):
        tpl = tpl.replace("{%d}" % i, v)
    return tpl


class Captain:
    """OpenAI-compatible chat client (Groq / Gemini) with retry on rate limits."""

    def __init__(self, provider: str):
        p = PROVIDERS[provider]
        self.provider = provider
        if p["env"] and not keys_for(p["env"]):
            raise RuntimeError(f"no {p['env']} set for the cockpit server")
        self.p, self.model = p, p["model"]
        self.http = httpx.AsyncClient(timeout=180)
        self.calls = self.prompt_tokens = self.completion_tokens = 0
        self.wait_ms = 0.0
        self.key_switches = 0

    def _key(self) -> str | None:
        return POOL.pick(self.p["env"], self.model) if self.p["env"] else "none"

    async def __call__(self, messages, tools) -> tuple[dict, dict]:
        body = {"model": self.model, "messages": messages, "tools": tools, **self.p.get("extra", {})}
        waits = 0
        for attempt in range(40):
            key = self._key()
            if key is None:  # every key is resting
                st = POOL.status(self.p["env"], self.model)
                if st["out_today"] >= st["total"]:
                    raise RuntimeError(f"{self.p['label']} has used up its free daily quota on all {st['total']} keys. "
                                       "Pick another captain in the top bar, or fly JEV direct (no frontier model needed).")
                wait = min(30, max(1, st["back_in_s"]))
                if waits >= 6:
                    break
                waits += 1
                BUS.emit("captain_wait", why=f"all {st['total']} keys at their per-minute limit", seconds=wait)
                self.wait_ms += wait * 1000
                await asyncio.sleep(wait)
                continue
            t0 = time.perf_counter()
            try:
                r = await self.http.post(self.p["base"] + "/chat/completions", json=body,
                                         headers={"Authorization": f"Bearer {key}"})
            except httpx.HTTPError as ex:
                BUS.emit("captain_wait", why=f"network {type(ex).__name__}", seconds=3)
                await asyncio.sleep(3)
                continue
            if r.status_code in (401, 403, 429):
                try:
                    j = r.json()
                    j = j[0] if isinstance(j, list) and j else j
                    detail = str((j.get("error") or {}).get("message", "") if isinstance(j, dict) else j)[:240]
                except (ValueError, AttributeError):
                    detail = r.text[:240]
                self.last_error = f"{r.status_code}: {detail}"
                daily = r.status_code == 429 and _is_daily(detail + r.text[:2000])
                ra = r.headers.get("retry-after")
                secs = float(ra) if ra and ra.replace(".", "").isdigit() else _retry_seconds(detail + r.text[:2000])
                if self.p["env"]:
                    POOL.refused(key, self.model, r.status_code, secs if r.status_code == 429 else 0, daily)
                    self.key_switches += 1
                    BUS.emit("captain_wait", why=("key out for today" if daily else "key at its limit" if r.status_code == 429
                                                  else "key rejected") + ", switching to the next key", detail=detail, seconds=0)
                    continue
                if r.status_code != 429:
                    raise RuntimeError(f"{r.status_code}: {detail}")
            if r.status_code in (429, 500, 503):
                wait = min(30, 3 * 2 ** min(attempt, 3))
                BUS.emit("captain_wait", why=f"provider answered {r.status_code}", seconds=wait)
                self.wait_ms += wait * 1000
                await asyncio.sleep(wait)
                continue
            if r.status_code != 200:
                raise RuntimeError(f"{r.status_code}: {r.text[:300]}")
            d = r.json()
            us = d.get("usage") or {}
            self.calls += 1
            self.prompt_tokens += us.get("prompt_tokens", 0)
            self.completion_tokens += us.get("completion_tokens", 0)
            return d["choices"][0]["message"], {"prompt_tokens": us.get("prompt_tokens", 0),
                                                "completion_tokens": us.get("completion_tokens", 0),
                                                "ms": round((time.perf_counter() - t0) * 1000)}
        raise RuntimeError(f"the frontier provider kept refusing ({getattr(self, 'last_error', '')[:160]}); try again in a minute")

    def usd(self) -> float:
        return (self.prompt_tokens * self.p["usd_in"] + self.completion_tokens * self.p["usd_out"]) / 1e6


class Cockpit:
    def __init__(self, jev_root: Path, state_dir: Path, browser, site_base: str, llm_tap_url: str):
        self.root, self.state = jev_root, state_dir
        self.browser = browser
        self.site_base = site_base.rstrip("/")
        self.tap_url = llm_tap_url
        self.skills_file = state_dir / "skills.json"
        self.skills = SkillsView(self.skills_file)
        self.missions = json.loads((Path(__file__).resolve().parent.parent / "missions.json").read_text())
        self.by_id = {m["id"]: {**m, "app": a["id"], "page": a["page"]} for a in self.missions["apps"] for m in a["missions"]}
        self.demo_tasks: dict[str, dict] = {}
        self.mcp: dict[str, McpProc] = {}
        self.guard = None
        self.public = False  # set per run: started through the tunnel by a visitor
        self.lock = asyncio.Lock()
        self.pending_confirm: asyncio.Future | None = None
        self.local_calls = 0          # counted by the LLM tap
        self.local_tokens = [0, 0]
        self.ghosts_file = state_dir / "ghosts.json"
        self.current: dict | None = None

    # ------------------------------------------------------------------ MCP servers
    def _env(self, guard: bool) -> dict:
        return {"JEV_CDP": self.browser.cdp_url, "JEV_GUARD": "block" if guard else "allow",
                "JEV_SKILLS": str(self.skills_file), "JEV_LLM": f"llamacpp:{self.tap_url}",
                "JEV_ARTIFACTS": str(self.state / "shots"), "JEV_TOOL_TIMEOUT": "120"}

    async def server(self, kind: str, guard: bool = False) -> McpProc:
        p = self.mcp.get(kind)
        if p and p.alive and (kind != "jev" or self.guard == guard):
            return p
        if p:
            await p.stop()
        BUS.emit("system", text=f"starting {'JEV' if kind == 'jev' else 'baseline browser'} MCP server"
                 + (f" (guard {'on' if guard else 'off'})" if kind == "jev" else ""))
        p = McpProc(kind, self.root, self._env(guard))
        await p.start()
        self.mcp[kind] = p
        if kind == "jev":
            self.guard = guard
        return p

    async def reload_skills(self):
        """JEV's SkillCache reads its file once at start and writes its whole in-memory copy back on every save, so
        after the cockpit edits the file (reset / forget) the JEV MCP process must restart, or it would keep using,
        and later restore, the forgotten skills."""
        p = self.mcp.pop("jev", None)
        if p:
            await p.stop()

    def _public_refusal(self, tool: str, args: dict) -> str | None:
        """On a run started by a public visitor, the captain may only use the cockpit's own test sites:
        no other URL, no running code in the page, no file access."""
        if any(w in tool for w in ("evaluate", "run_code", "file_upload", "install", "pdf", "tabs")):
            return f"STATUS: failed (cockpit: {tool} is switched off on the public demo)"
        urls = re.findall(r"[a-z][a-z0-9+.-]*://[^\s\"']+|\b(?:www\.|localhost|\d+\.\d+\.\d+\.\d+)[^\s\"']*",
                          json.dumps(args), re.I)
        bad = [u for u in urls if not u.startswith(self.site_base + "/")]
        if bad:
            return f"STATUS: failed (cockpit: the public demo only opens its own test sites, not {bad[0][:80]})"
        return None

    async def mcp_call(self, kind: str, tool: str, args: dict, by: str) -> str:
        if self.public and by == "captain":
            refusal = self._public_refusal(tool, args)
            if refusal:
                BUS.emit("mcp_call", server=kind, tool=tool, args=args, by=by)
                BUS.emit("mcp_result", server=kind, tool=tool, text=refusal, ms=0, chars=len(refusal), by=by)
                return refusal
        srv = await self.server(kind, self.guard if kind == "jev" else False)
        BUS.emit("mcp_call", server=kind, tool=tool, args=args, by=by)
        t0 = time.perf_counter()
        try:
            text = await srv.call(tool, args)
        except Exception as ex:  # noqa: BLE001
            text = f"STATUS: failed (cockpit: {type(ex).__name__}: {str(ex)[:200]})"
        ms = round((time.perf_counter() - t0) * 1000)
        BUS.emit("mcp_result", server=kind, tool=tool, text=text, ms=ms, chars=len(text), by=by)
        self._mcp_stats["calls"] += 1
        self._mcp_stats["chars"] += len(text)
        return text

    # ------------------------------------------------------------------ guard
    async def ask_human(self, text: str, held: list[str], category: str = "") -> bool:
        loop = asyncio.get_running_loop()
        self.pending_confirm = loop.create_future()
        t0 = time.perf_counter()
        BUS.emit("guard", text=text, held=held, category=category)
        try:
            ok = await asyncio.wait_for(self.pending_confirm, 180)
        except asyncio.TimeoutError:
            ok = False
        self.pending_confirm = None
        self._human_ms += (time.perf_counter() - t0) * 1000
        BUS.emit("guard_decision", approved=ok)
        return ok

    def confirm(self, approve: bool):
        if self.pending_confirm and not self.pending_confirm.done():
            self.pending_confirm.set_result(approve)
            return True
        return False

    # ------------------------------------------------------------------ mission
    async def run(self, req: dict):
        if self.lock.locked():
            raise RuntimeError("a mission is already flying")
        async with self.lock:
            await self._run(req)

    def all_missions(self) -> dict:
        """missions.json plus Agent A's demo apps (re-read from jev/bench/demo_tasks.py each time)."""
        apps, self.demo_tasks = demo_apps.load()
        for a in apps:
            for m in a["missions"]:
                self.by_id[m["id"]] = {**m, "app": a["id"], "page": "demo/" + self.demo_tasks[m["id"]]["path"]}
        return {**self.missions, "apps": self.missions["apps"] + apps}

    async def _demo_setup(self, t: dict, url: str, guard: bool):
        """Fresh app state (?reset) and the task's set-up steps, before the pilot gets the task."""
        await self.server("jev", guard)  # same guard setting as the flight, so JEV is not restarted in between
        await self.mcp_call("jev", "jev_open", {"url": url + "?reset"}, by="setup")
        if t.get("start"):
            await self.mcp_call("jev", "jev_act", {"actions": t["start"]}, by="setup")
        await self.mcp_call("jev", "jev_open", {"url": url}, by="setup")
        self._mcp_stats = {"calls": 0, "chars": 0}  # set-up is not part of the flight's cost

    async def _run(self, req: dict):
        self.public = bool(req.get("_public"))
        mode = req.get("mode", "direct")
        if (req.get("mission") or "").startswith("demo:"):
            self.all_missions()
        m = self.by_id.get(req.get("mission") or "")
        demo = self.demo_tasks.get(m["id"]) if m and m.get("demo") else None
        values = req.get("values") or (m["values"] if m else [])
        if m:
            task = fill(m["tpl"], values)
            expect = {k: fill(v, values) for k, v in (m.get("expect") or {}).items()}
            page = m["page"]
            app = m["app"]
            guard = bool(req.get("guard", m.get("guard", False)))
            title = m["title"]
        else:
            task = (req.get("task") or "").strip()
            expect = req.get("expect") or None
            app = req.get("app") or "messenger"
            page = next((a["page"] for a in self.all_missions()["apps"] if a["id"] == app), self.missions["apps"][0]["page"])
            guard = bool(req.get("guard", False))
            title = "Free prompt"
        if not task:
            raise RuntimeError("empty task")
        url = f"{self.site_base}/{page}"
        provider = req.get("provider", "groq")
        meta = {"mode": mode, "mission": m["id"] if m else None, "title": title, "task": task, "values": values,
                "expect": expect, "app": app, "site": url, "guard": guard,
                "provider": provider if mode != "direct" else None,
                "captain": PROVIDERS[provider]["label"] if mode != "direct" else None, "tour_step": req.get("tour_step")}
        self.current = meta
        self._mcp_stats = {"calls": 0, "chars": 0}
        self._human_ms = 0.0
        calls0, tok0 = self.local_calls, list(self.local_tokens)
        skills_before = self.skills.view()
        BUS.start_flight(meta)
        t0 = time.perf_counter()
        result: dict = {"status": "fail"}
        captain = None
        try:
            await self.browser.clear_site_state(self.site_base.rsplit("/", 1)[0] if "/sites" in self.site_base else self.site_base)
            if demo:
                await self._demo_setup(demo, url, guard if mode != "baseline" else False)
            if mode == "direct":
                result = await self._direct(task, expect, url, guard)
            else:
                captain = Captain(provider)
                result = await self._captain(captain, "jev" if mode == "captain" else "baseline", task, expect, url, guard)
        except Exception as ex:  # noqa: BLE001
            while isinstance(ex, BaseExceptionGroup) and ex.exceptions:
                ex = ex.exceptions[0]
            BUS.emit("error", text=f"{type(ex).__name__}: {str(ex)[:300]}")
            result = {"status": "fail", "reason": str(ex)[:300], "route": "none"}
        if demo and result.get("status") not in ("denied",) and result.get("route") != "none":
            ok, why = await demo_apps.score(self.browser.page, demo)
            BUS.emit("verify", ok=ok, why=why, expect={"ground_truth": demo["name"]}, by="app state")
            if result.get("status") == "done" and not ok:
                result = {**result, "status": "unverified", "reason": why}
            elif ok and result.get("status") != "done":
                # the chore is done even though the pilot did not say so (e.g. the 4B model kept going)
                result = {**result, "status": "done",
                          "reason": f"{why}, although the pilot reported: {result.get('reason') or result.get('status')}"}
        changes = SkillsView.diff(skills_before, self.skills.view())
        for c in changes:
            BUS.emit("skill_change", **c)
        BUS.emit("skills", skills=self.skills.view())
        metrics = {"status": result.get("status"), "route": result.get("route"), "reason": result.get("reason", ""),
                   "wall_ms": round((time.perf_counter() - t0) * 1000), "human_ms": round(self._human_ms),
                   "api_wait_ms": round(captain.wait_ms) if captain else 0, "local_calls": self.local_calls - calls0,
                   "local_prompt_tokens": self.local_tokens[0] - tok0[0], "local_output_tokens": self.local_tokens[1] - tok0[1],
                   "mcp_calls": self._mcp_stats["calls"], "mcp_chars": self._mcp_stats["chars"],
                   "frontier_calls": captain.calls if captain else 0,
                   "frontier_tokens": (captain.prompt_tokens + captain.completion_tokens) if captain else 0,
                   "frontier_prompt_tokens": captain.prompt_tokens if captain else 0,
                   "frontier_usd": round(captain.usd(), 5) if captain else 0, "skill_changes": changes}
        self._save_ghost(meta, metrics)
        BUS.end_flight(**metrics)
        self.current = None

    async def _direct(self, task, expect, url, guard) -> dict:
        await self.server("jev", guard)
        await self.mcp_call("jev", "jev_open", {"url": url}, by="cockpit")
        preds = self.skills.predict(url, task)
        BUS.emit("route_predict", route="autopilot" if preds else "copilot", paths=preds)
        args = {"goal": task}
        if expect:
            args["expect"] = expect
        text = await self.mcp_call("jev", "jev_task", args, by="cockpit")
        rep = parse_task_report(text)
        BUS.emit("receipt", **rep)
        if rep["status"] == "needs_confirmation":
            held = [s.get("name", "") for s in rep["steps"] if s.get("kind") == "step" and not s.get("ok")][-1:]
            if await self.ask_human(rep["reason"], held, guard_category(rep.get("head", ""))):
                text = await self.mcp_call("jev", "jev_confirm", {}, by="human")
                rep = parse_task_report(text)
                BUS.emit("receipt", **rep, after_confirm=True)
            else:
                rep = {**rep, "status": "denied", "reason": "the human denied the irreversible step"}
        BUS.emit("verify", ok=rep["status"] == "done", why=rep.get("reason", ""), expect=expect)
        return rep

    async def _captain(self, cap: Captain, kind: str, task, expect, url, guard) -> dict:
        srv = await self.server(kind, guard)
        # both arms start with the start page already open, like a user who has the site in front of them;
        # otherwise a captain that skips the open call works on whatever page the previous flight left behind
        if not self.browser.page.url.split("?")[0].split("#")[0] == url.split("?")[0]:
            await self.browser.goto(url)
        tools = [t for t in srv.tools if t.name not in SKIP_TOOLS]
        oa_tools = [{"type": "function", "function": {"name": t.name, "description": (t.description or "")[:1500],
                                                      "parameters": t.input_schema}} for t in tools]
        system = CAPTAIN_SYSTEM + (CAPTAIN_JEV_HINT if kind == "jev" else "")
        if srv.instructions:
            system += f"\n\nInstructions from the browser tool server:\n{srv.instructions}"
        user = f"Start URL: {url}\nTask: {task}"
        if expect and expect.get("text"):
            user += f'\nSuccess shows the text: "{expect["text"]}"'
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        BUS.emit("captain_task", text=user, tools=[t.name for t in tools], server=kind)
        last_rep: dict = {"status": "fail", "route": "none"}
        final = ""
        # public visitors get a shorter leash, so a typo (a contact that does not exist) cannot drain the free keys
        for turn in range((8 if kind == "jev" else 16) if self.public else (16 if kind == "jev" else 30)):
            msg, usage = await cap(messages, oa_tools)
            msg = {k: v for k, v in msg.items() if v is not None and k not in ("reasoning", "reasoning_content")}
            messages.append(msg)
            calls = msg.get("tool_calls") or []
            content = msg.get("content") or ""
            if isinstance(content, list):
                content = " ".join(p.get("text", "") for p in content if isinstance(p, dict))
            BUS.emit("captain_msg", turn=turn, content=content[:4000],
                     tool_calls=[{"name": c["function"]["name"], "args": c["function"].get("arguments", "")[:3000]} for c in calls],
                     input_tail=json.dumps(messages[-3:-1], default=str)[-6000:], total_prompt_tokens=cap.prompt_tokens,
                     total_completion_tokens=cap.completion_tokens, **usage)
            if not calls:
                final = content
                break
            for c in calls:
                name = c["function"]["name"]
                try:
                    args = json.loads(c["function"].get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                if name == "jev_task":
                    BUS.emit("route_predict", route="autopilot" if self.skills.predict(url, args.get("goal", "")) else "copilot",
                             paths=self.skills.predict(url, args.get("goal", "")))
                text = await self.mcp_call(kind, name, args, by="captain")
                if name in ("jev_task", "jev_confirm"):
                    rep = parse_task_report(text)
                    BUS.emit("receipt", **rep)
                    last_rep = rep
                    if rep["status"] == "needs_confirmation":
                        if await self.ask_human(rep["reason"], [], guard_category(rep.get("head", ""))):
                            text += "\n\nCOCKPIT: the human APPROVED the held step. Call jev_confirm now."
                        else:
                            text += "\n\nCOCKPIT: the human DENIED the held step. Do not run it; reply FINAL."
                elif name == "jev_act":
                    rep = parse_act_report(text)
                    BUS.emit("receipt_act", **rep)
                    last_rep = {"status": rep["status"], "route": "direct", "steps": rep["steps"]}
                messages.append({"role": "tool", "tool_call_id": c["id"], "content": text})
        else:
            final = "(turn budget exhausted)"
        ok, why = await self._check(expect)
        BUS.emit("captain_final", text=final[:2000])
        BUS.emit("verify", ok=ok, why=why, expect=expect, by="cockpit")
        route = last_rep.get("route") if kind == "jev" else "manual"
        return {"status": "done" if ok else "fail", "route": route or "captain", "reason": why}

    async def _check(self, expect) -> tuple[bool, str]:
        """Ground truth for captain runs: the cockpit checks the page itself."""
        if not expect:
            return True, "no expectation given"
        try:
            page = self.browser.page
            if expect.get("url"):
                return (expect["url"] in page.url), f'url {"contains" if expect["url"] in page.url else "lacks"} {expect["url"]}'
            body = await page.inner_text("body")
            t = expect.get("text", "")
            return (t in body), (f'page shows "{t}"' if t in body else f'page does not show "{t}"')
        except Exception as ex:  # noqa: BLE001
            return False, f"check failed: {ex}"

    # ------------------------------------------------------------------ ghosts (for comparisons)
    def ghosts(self) -> dict:
        try:
            return json.loads(self.ghosts_file.read_text())
        except (OSError, json.JSONDecodeError):
            return {}

    def _save_ghost(self, meta, metrics):
        if metrics.get("status") != "done" or not meta.get("mission"):
            return
        g = self.ghosts()
        g.setdefault(meta["mission"], {})[meta["mode"] + ("_" + metrics.get("route", "") if meta["mode"] == "direct" else "")] = {
            **{k: metrics.get(k, 0) for k in ("wall_ms", "api_wait_ms", "human_ms", "local_calls", "frontier_tokens", "frontier_calls", "frontier_usd", "mcp_calls", "mcp_chars")},
            "provider": meta.get("provider") if meta["mode"] != "direct" else None}
        self.ghosts_file.write_text(json.dumps(g, indent=1))

    async def stop(self):
        for p in self.mcp.values():
            await p.stop()

