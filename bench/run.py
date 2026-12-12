"""JEV benchmark harness.

Configurations (all use the same local model, browser, and tasks):
  step_full    conventional loop: full JSON snapshot, ONE action per inference
  step_compact ablation: compact/filtered snapshot, one action per inference
  batch        JEV: compact snapshot, batched plan, open-loop execution, deterministic verify
  cache        JEV skill cache: replay a previously successful run with new parameters
  macro        big-model direct path: semantic actions resolved deterministically
               (local model only invoked to repair unresolvable steps)

usage: uv run python -m bench.run --preset qwen3.5-4b --configs step_full,batch,cache,macro --reps 1 -v
"""
from __future__ import annotations

import argparse
import asyncio
import functools
import http.server
import json
import statistics
import threading
import time
from pathlib import Path

from playwright.async_api import async_playwright

from jev.engine import Engine
from jev.llm import make_llm
from jev import serve_model
from jev.observer import approx_tokens, instrument, observe, render, render_json_full
from jev.skills import SkillCache

from .tasks import TASKS

ROOT = Path(__file__).resolve().parent.parent
PORT = int(__import__("os").environ.get("JEV_BENCH_PORT", "8765"))


def serve():
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT / "sites"))
    h.log_message = lambda *a, **k: None  # noqa
    h = type("QuietHandler", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *a, **k: None})
    h = functools.partial(h, directory=str(ROOT / "sites"))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


async def state(page) -> dict:
    try:
        return json.loads(await page.evaluate("() => localStorage.getItem('jev_state') || '{}'"))
    except Exception:
        await page.wait_for_load_state()
        return json.loads(await page.evaluate("() => localStorage.getItem('jev_state') || '{}'"))


async def run_one(browser, llm, t: dict, config: str, skills: SkillCache | None, verbose=False,
                  trace_dir: Path | None = None, rep_i: int = 0) -> dict:
    ctx = await browser.new_context(viewport={"width": 1280, "height": 900})
    await instrument(ctx)
    page = await ctx.new_page()
    await page.goto(f"http://127.0.0.1:{PORT}/{t['page']}")
    await page.wait_for_load_state("domcontentloaded")
    task, check, expect = t["task"], t["check"], t["expect"]
    if config == "cache" and t.get("alt"):
        task, check, expect = t["alt"]
    kw = dict(skills=skills)
    if config == "step_full":
        eng = Engine(page, llm, mode="step", compress=False, **kw)
    elif config == "step_compact":
        eng = Engine(page, llm, mode="step", compress=True, **kw)
    else:
        eng = Engine(page, llm, mode="batch", compress=True, **kw)

    # what would a big model have to read to start this task itself?
    snap0 = await observe(page)
    full_tok, compact_tok = approx_tokens(render_json_full(snap0)), approx_tokens(render(snap0, task, 60))

    t0 = time.perf_counter()
    try:
        if config == "macro":
            rep = await eng.run_actions(t["macro"], expect=expect)
        else:
            steps = 14 if config.startswith("step") else 8
            rep = await eng.run_task(task, expect=expect, max_steps=steps,
                                     use_cache=(config == "cache"))
        err = ""
    except Exception as ex:  # noqa: BLE001
        rep, err = None, repr(ex)[:300]
    wall = (time.perf_counter() - t0) * 1000
    st = await state(page)
    try:
        success = bool(check(st))
    except Exception:
        success = False
    await ctx.close()
    row = {"task": t["name"], "config": config, "success": success, "wall_ms": round(wall),
           "error": err, "start_page_tokens_full": full_tok, "start_page_tokens_compact": compact_tok,
           "n_elements": len(snap0.elements), "observe_ms": round(snap0.ms, 1), "task_text": task, "expect": expect}
    if rep:
        row.update({k: v for k, v in rep.summary().items() if k not in ("ms",)})
        if trace_dir:
            write_trace(trace_dir, t, task, config, rep_i, row, rep, st)
    elif trace_dir:
        (trace_dir / f"{t['name']}__{config}__rep{rep_i}.md").write_text(f"# {t['name']} · {config} · rep {rep_i}: **FAIL**\n\nCrashed: `{err}`\n")
    if verbose:
        print(f"  [{config}] {t['name']}: {'OK ' if success else 'FAIL'} {wall/1000:.2f}s "
              f"llm={row.get('llm_calls')} ptok={row.get('prompt_tokens')} status={row.get('status')} {row.get('reason','')[:90]}")
        for a in row.get("actions", []):
            print("      ", a[:160])
    return row


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preset", default="", help="llama.cpp preset to launch (see jev.serve_model --list)")
    ap.add_argument("--llm", default="llamacpp", help="llamacpp | llamacpp:<url> | ollama:<model>")
    ap.add_argument("--configs", default="step_full,step_compact,batch,cache,macro")
    ap.add_argument("--tasks", default="")
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--out", default="")
    ap.add_argument("-v", action="store_true")
    ap.add_argument("--trace", default="", help="directory for per-step logs (prompt, raw model JSON, executed actions)")
    args = ap.parse_args()
    serve()
    server = None
    if args.preset:
        logd = ROOT / "results" / "logs"
        logd.mkdir(parents=True, exist_ok=True)
        t0 = time.perf_counter()
        server = serve_model.start(args.preset, log=logd / f"llama-{args.preset}.log")
        print(f"{args.preset} loaded in {time.perf_counter()-t0:.1f}s")
    model_name = args.preset or args.llm
    llm = make_llm(args.llm)
    await llm.warm()
    configs = args.configs.split(",")
    tasks = [t for t in TASKS if not args.tasks or t["name"] in args.tasks.split(",")]
    rows = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        for rep in range(args.reps):
            skills = SkillCache()  # fresh per repetition; 'batch' populates it, 'cache' uses it
            for t in tasks:
                for c in configs:
                    if c == "cache" and "batch" not in configs:
                        # need a populated cache: run batch silently first
                        await run_one(browser, llm, t, "batch", skills)
                    if t["name"] == "repair_wrong_labels" and c != "macro":
                        continue  # this task exists to test macro repair
                    r = await run_one(browser, llm, t, c, skills, args.v,
                                      Path(args.trace) if args.trace else None, rep)
                    r["rep"] = rep
                    r["model"] = model_name
                    rows.append(r)
        await browser.close()
    await llm.aclose()
    if server:
        serve_model.stop(server)
    out = Path(args.out or ROOT / "results" / f"bench_{model_name.replace(':', '_')}_{int(time.time())}.json")
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(rows, indent=1))
    if args.trace:
        write_trace_index(Path(args.trace), rows, model_name)
    print_summary(rows)
    print("saved", out)


def write_trace(d: Path, t: dict, task: str, config: str, rep_i: int, row: dict, rep, state: dict):
    """One readable markdown log per run + a machine-readable JSONL line."""
    from jev.planner import SYSTEM_BATCH, SYSTEM_STEP
    d.mkdir(parents=True, exist_ok=True)
    sysp = d / "SYSTEM_PROMPT.md"
    if not sysp.exists():
        sysp.write_text("# System prompts (identical for every step)\n\n## batch mode\n\n```\n" + SYSTEM_BATCH
                        + "```\n\n## one-action-per-step mode\n\n```\n" + SYSTEM_STEP + "```\n")
    name = f"{t['name']}__{config}__rep{rep_i}"
    ok = "PASS" if row["success"] else "FAIL"
    L = [f"# {t['name']} · {config} · rep {rep_i}: **{ok}** ({row['wall_ms']/1000:.2f} s, "
         f"{row.get('llm_calls', 0)} model calls)\n",
         f"- **Task:** {task}", f"- **Start page:** /{t['page']}",
         f"- **Expectation checked by the engine:** `{json.dumps(row.get('expect', t['expect']))}`",
         f"- **Engine verdict:** {row.get('status')}: {row.get('reason', '')}",
         f"- **Ground truth (app state after the run):** `{json.dumps(state)}` → {ok}",
         "- System prompt: see [SYSTEM_PROMPT.md](SYSTEM_PROMPT.md)\n"]
    for e in rep.trace:
        if e["kind"] == "cache replay":
            L.append(f"## Step 0: skill-cache replay, remembered path {e.get('variant', 1)} (no model call)\n")
        else:
            if e["llm_ms"]:
                L.append(f"## Step {e['step']}: model call ({e['llm_ms']} ms, {e['prompt_tokens']} prompt tokens "
                         f"of which {e['cached_prompt_tokens']} reused from cache, {e['output_tokens']} output tokens)\n")
            else:
                import re as _re
                m = _re.search(r'"n_prompt_tokens":(\d+)', e["raw_output"])
                size = f"{int(m.group(1)):,} tokens (counted by the server)" if m else f"~{e['prompt_tokens']:,} tokens (estimated)"
                L.append(f"## Step {e['step']}: model call FAILED (prompt was {size})\n")
            up = e["user_prompt"]
            if len(up) > 20000:
                up = (up[:4000] + f"\n\n... [{len(up) - 4000:,} more characters not shown; the whole prompt was "
                      f"{len(up):,} characters, ~{len(up)//4:,} tokens]")
            L.append("### Input (user message sent to the model)\n\n```text\n" + up + "\n```\n")
            raw = e["raw_output"]
            try:
                raw = json.dumps(json.loads(raw), indent=2, ensure_ascii=False)
            except Exception:
                pass
            L.append("### Model output (raw JSON)\n\n```json\n" + raw + "\n```\n")
        L.append("### What the engine executed\n")
        L += [f"- `{x}`" for x in e.get("executed", [])] or ["- (nothing)"]
        L.append("")
    (d / f"{name}.md").write_text("\n".join(L))
    with open(d / "trace.jsonl", "a") as f:
        f.write(json.dumps({"task": t["name"], "config": config, "rep": rep_i, "success": row["success"],
                            "task_text": task, "steps": rep.trace}, ensure_ascii=False) + "\n")


def write_trace_index(d: Path, rows: list[dict], model: str):
    """Generated index of all traced runs (rebuilt from the results rows at the end of a run)."""
    L = [f"# Trace index: {model}\n",
         "Every file here is generated by `bench/run.py --trace`. Test cases come from `bench/tasks.py`;",
         "the model's instructions are in [SYSTEM_PROMPT.md](SYSTEM_PROMPT.md).\n",
         "Run types (in the file name):",
         "- `batch`: **JEV**. Compact page view; the model plans a whole batch of actions per call.",
         "- `step_full`: **conventional baseline**. Full page as JSON; the model may emit ONE action per call.",
         "  It runs on the same JEV executor (load waits, typed actions, audit), so it is a strong baseline.",
         "- `cache`: **JEV skill-cache replay** with new parameters. No model call at all.\n",
         "| run | type | result | seconds | model calls | prompt tokens |", "|---|---|---|---|---|---|"]
    kind = {"batch": "JEV", "step_full": "conventional", "cache": "JEV cache", "step_compact": "ablation", "macro": "JEV direct"}
    for r in sorted(rows, key=lambda r: (r["task"], r["config"], r["rep"])):
        name = f"{r['task']}__{r['config']}__rep{r['rep']}"
        if not (d / f"{name}.md").exists():
            continue
        L.append(f"| [{name}]({name}.md) | {kind.get(r['config'], r['config'])} | {'PASS' if r['success'] else 'FAIL'} | "
                 f"{r['wall_ms']/1000:.2f} | {r.get('llm_calls', 0)} | {r.get('prompt_tokens', 0)} |")
    (d / "INDEX.md").write_text("\n".join(L) + "\n")


def print_summary(rows):
    print("\n| config | success | mean wall s | median wall s | LLM calls/task | prompt tok/task | output tok/task | observations/task |")
    print("|---|---|---|---|---|---|---|---|")
    for c in dict.fromkeys(r["config"] for r in rows):
        rs = [r for r in rows if r["config"] == c]
        n = len(rs)
        ok = sum(r["success"] for r in rs)
        m = lambda k: statistics.mean(r.get(k) or 0 for r in rs)
        print(f"| {c} | {ok}/{n} | {m('wall_ms')/1000:.2f} | {statistics.median(r['wall_ms'] for r in rs)/1000:.2f} | "
              f"{m('llm_calls'):.1f} | {m('prompt_tokens'):.0f} | {m('output_tokens'):.0f} | {m('observations'):.1f} |")


if __name__ == "__main__":
    asyncio.run(main())
