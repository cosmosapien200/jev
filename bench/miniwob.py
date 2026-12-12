"""Run JEV on the MiniWoB++ benchmark and log everything.

MiniWoB++ (Farama Foundation) is ~125 small web tasks, each a page that generates a random problem
from a seed, shows an instruction ("Select Kenny from the list and click Submit."), and scores the
episode itself (raw reward in [-1, 1]; success = reward > 0, as in the MiniWoB papers).
We drive each episode exactly like BrowserGym does: load the task page, seed it, call
core.startEpisodeReal(), give the agent the instruction, stop when the page reports the episode done.

JEV gets the instruction as a delegated task (`Engine.run_task`, batch mode, no skill cache) with the
stop condition `WOB_DONE_GLOBAL`. It never sees the reward.

Everything is logged per episode (for failure analysis and later fine-tuning data):
  results/miniwob/<model>/episodes.jsonl   one JSON line per episode: instruction, reward, engine verdict,
                                           every model call (system + user prompt, raw JSON output, tokens,
                                           timing), the full unfiltered page snapshot at each step, and
                                           every executed action with its result
  results/miniwob/<model>/traces/*.md      the same, readable (generated)
  results/miniwob/<model>/pages/<ep>/      start/end screenshot and start/end HTML of the task area
  results/miniwob/<model>/SUMMARY.md       generated: success per task, failure categories
usage:
  uv run python -m bench.miniwob --preset qwen3.5-4b --seeds 3
  uv run python -m bench.miniwob --tasks click-button,enter-text --seeds 1 -v
Needs a MiniWoB++ checkout: MINIWOB_DIR (default ../miniwob-plusplus/miniwob/html).
"""
from __future__ import annotations

import argparse
import asyncio
import functools
import http.server
import json
import os
import statistics
import threading
import time
from collections import Counter, defaultdict
from pathlib import Path

from playwright.async_api import async_playwright

from jev import serve_model
from jev.engine import Engine
from jev.llm import make_llm
from jev.observer import instrument, observe, render
from jev.planner import SYSTEM_BATCH

ROOT = Path(__file__).resolve().parent.parent
MINIWOB = Path(os.environ.get("MINIWOB_DIR", ROOT.parent / "miniwob-plusplus" / "miniwob" / "html"))
PORT = int(os.environ.get("JEV_MINIWOB_PORT", "8767"))

# Tasks whose solution needs mouse coordinates, dragging, drawing or text selection. JEV's action
# space (click/fill/select/check/press/scroll/hover on elements) cannot express them. Declared
# before running; they are still run and reported, but kept out of the headline "actionable" score.
NEEDS_COORDINATES = {
    "bisect-angle", "chase-circle", "circle-center", "drag-box", "drag-circle", "drag-cube", "drag-items",
    "drag-items-grid", "drag-shapes", "drag-shapes-2", "drag-single-shape", "drag-sort-numbers",
    "draw-circle", "draw-line", "find-midpoint", "highlight-text", "highlight-text-2", "moving-items",
    "resize-textarea", "right-angle", "text-editor", "use-colorwheel", "use-colorwheel-2",
    "use-slider", "use-slider-2",
}

START_JS = """async (seed) => {
  core.EPISODE_MAX_TIME = 600000;            // no time pressure: we measure time ourselves
  Math.seedrandom(String(seed));
  core.startEpisodeReal();
  // MiniWoB's score/timer panel is harness chrome (MiniWoB's own DOM observation skips it too)
  const rd = document.getElementById('reward-display'); if (rd) rd.style.display = 'none';
  for (let i = 0; i < 40 && !WOB_TASK_READY; i++) await new Promise(r => setTimeout(r, 50));
  return core.getUtterance();
}"""
RESULT_JS = """() => ({done: WOB_DONE_GLOBAL, raw_reward: WOB_RAW_REWARD_GLOBAL,
                       reward: WOB_REWARD_GLOBAL, reason: WOB_REWARD_REASON})"""
AREA_HTML_JS = "() => (document.getElementById('wrap') || document.body).outerHTML"


def all_tasks() -> list[str]:
    return sorted(p.stem for p in (MINIWOB / "miniwob").glob("*.html"))


def serve():
    h = type("Quiet", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *a, **k: None})
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(h, directory=str(MINIWOB)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def classify(row: dict) -> str:
    """Failure category, decided from logged facts only."""
    if row["success"]:
        return "success"
    if row.get("error"):
        return "crash" if "Timeout" not in row["error"] else "episode timeout"
    if row["start_elements"] == 0:
        return "observer saw no actionable elements"
    if row["env_done"]:
        return "wrong answer (episode ended with reward <= 0)"
    r = row.get("reason", "")
    if "model call failed" in r:
        return "model call failed"
    if "planner gave up" in r:
        return "model gave up"
    if "budget" in r:
        return "step budget exhausted (never finished)"
    return "other: " + r[:60]


async def run_episode(browser, llm, task: str, seed: int, out: Path, max_steps: int, timeout: float) -> dict:
    ep = f"{task}__s{seed}"
    pdir = out / "pages" / ep
    pdir.mkdir(parents=True, exist_ok=True)
    ctx = await browser.new_context(viewport={"width": 800, "height": 600})
    await instrument(ctx)
    page = await ctx.new_page()
    console: list[str] = []
    page.on("console", lambda m: console.append(f"{m.type}: {m.text}"[:300]))
    page.on("pageerror", lambda e: console.append(f"pageerror: {e}"[:300]))
    await page.goto(f"http://127.0.0.1:{PORT}/miniwob/{task}.html")
    await page.wait_for_load_state("load")
    utterance = await page.evaluate(START_JS, seed)
    if isinstance(utterance, dict):  # some tasks (email-inbox-*-nl) return {utterance, fields}
        utterance = utterance.get("utterance", "")
    await page.wait_for_timeout(100)
    snap0 = await observe(page)
    await page.screenshot(path=str(pdir / "start.png"))
    (pdir / "start.html").write_text(await page.evaluate(AREA_HTML_JS))

    eng = Engine(page, llm, mode="batch", compress=True)
    eng.trace_snapshots = True
    t0 = time.perf_counter()
    rep, err = None, ""
    try:
        rep = await asyncio.wait_for(
            eng.run_task(utterance, expect={"js": "WOB_DONE_GLOBAL"}, max_steps=max_steps, use_cache=False),
            timeout)
    except Exception as ex:  # noqa: BLE001
        err = f"{type(ex).__name__}: {str(ex)[:300]}"
    wall = (time.perf_counter() - t0) * 1000
    res = await page.evaluate(RESULT_JS)
    try:
        await page.screenshot(path=str(pdir / "end.png"))
        (pdir / "end.html").write_text(await page.evaluate(AREA_HTML_JS))
    except Exception:
        pass
    await ctx.close()

    row = {"episode": ep, "task": task, "seed": seed, "instruction": utterance,
           "needs_coordinates": task in NEEDS_COORDINATES,
           "success": bool(res["done"] and (res["raw_reward"] or 0) > 0),
           "raw_reward": res["raw_reward"], "env_done": bool(res["done"]), "env_reason": res["reason"],
           "wall_ms": round(wall), "error": err, "start_elements": len(snap0.elements),
           "start_render": render(snap0, utterance, 60), "console": console[-20:]}
    if rep:
        s = rep.summary()
        row.update({k: s[k] for k in ("status", "reason", "llm_calls", "llm_ms", "prompt_tokens",
                                      "output_tokens", "replans", "actions")})
        row["trace"] = rep.trace
    else:
        row.update({"status": "crash", "reason": err, "llm_calls": None, "actions": [], "trace": []})
    row["category"] = classify(row)
    write_trace(out / "traces", row)
    return row


def write_trace(d: Path, r: dict):
    d.mkdir(parents=True, exist_ok=True)
    ok = "PASS" if r["success"] else "FAIL"
    L = [f"# {r['episode']}: **{ok}** (reward {r['raw_reward']}, {r['wall_ms']/1000:.2f} s, "
         f"{r.get('llm_calls') or 0} model calls)\n",
         f"- **Instruction:** {r['instruction']}",
         f"- **Result:** {r['category']}; page says done={r['env_done']}, reason={r['env_reason']!r}",
         f"- **Engine verdict:** {r.get('status')}: {r.get('reason', '')}",
         f"- **Screenshots / HTML:** [start](../pages/{r['episode']}/start.png) · "
         f"[end](../pages/{r['episode']}/end.png) · [start html](../pages/{r['episode']}/start.html)",
         "- System prompt: see [SYSTEM_PROMPT.md](SYSTEM_PROMPT.md)\n"]
    if r["error"]:
        L.append(f"**Crashed:** `{r['error']}`\n")
    for e in r.get("trace", []):
        L.append(f"## Step {e['step']}: model call ({e['llm_ms']} ms, {e['prompt_tokens']} prompt tokens, "
                 f"{e['cached_prompt_tokens']} cached, {e['output_tokens']} output tokens)\n")
        L.append("### Input\n\n```text\n" + e["user_prompt"] + "\n```\n")
        L.append("### Model output\n\n```json\n" + _pretty(e["raw_output"]) + "\n```\n")
        L.append("### Executed\n")
        L += [f"- `{x}`" for x in e.get("executed", [])] or ["- (nothing)"]
        L.append("")
    if r.get("console"):
        L.append("## Browser console (last lines)\n\n```text\n" + "\n".join(r["console"]) + "\n```\n")
    (d / f"{r['episode']}.md").write_text("\n".join(L))


def _pretty(raw: str) -> str:
    try:
        return json.dumps(json.loads(raw), indent=1)
    except Exception:
        return raw


def write_summary(out: Path, rows: list[dict], model: str):
    by_task = defaultdict(list)
    for r in rows:
        by_task[r["task"]].append(r)
    rate = lambda rs: sum(r["success"] for r in rs) / len(rs) if rs else 0.0
    act = [r for r in rows if not r["needs_coordinates"]]
    per_task_act = [rate(v) for t, v in by_task.items() if t not in NEEDS_COORDINATES]
    ok_rows = [r for r in rows if r["success"]]
    summary = {
        "model": model, "episodes": len(rows), "tasks": len(by_task),
        "success_all": round(rate(rows), 3),
        "success_actionable_episodes": round(rate(act), 3),
        "success_actionable_task_mean": round(statistics.mean(per_task_act), 3) if per_task_act else 0,
        "actionable_tasks": len(per_task_act),
        "median_s_success": round(statistics.median(r["wall_ms"] for r in ok_rows) / 1000, 2) if ok_rows else None,
        "mean_calls_success": round(statistics.mean(r["llm_calls"] or 0 for r in ok_rows), 2) if ok_rows else None,
        "categories": Counter(r["category"] for r in act).most_common(),
        "per_task": {t: {"success": sum(r["success"] for r in v), "n": len(v),
                         "categories": Counter(r["category"] for r in v).most_common()}
                     for t, v in sorted(by_task.items())},
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    L = [f"# MiniWoB++ results: JEV + {model}\n",
         "_Generated by `bench/miniwob.py` from `episodes.jsonl`; do not edit._\n",
         "Each episode: the task page is seeded, JEV gets the instruction as one delegated task "
         "(batch mode, no skill cache, up to 8 model calls), and the page itself scores it. Success = reward > 0.",
         f"Tasks that need mouse coordinates, dragging, drawing or text selection ({len(NEEDS_COORDINATES)}, listed "
         "in the code before running) are run but kept out of the 'actionable' score.\n",
         "| | value |", "|---|---|",
         f"| episodes | {summary['episodes']} ({summary['tasks']} tasks) |",
         f"| success, all tasks | {summary['success_all']:.1%} |",
         f"| success, actionable tasks ({summary['actionable_tasks']}), per episode | {summary['success_actionable_episodes']:.1%} |",
         f"| success, actionable tasks, mean of per-task rates | {summary['success_actionable_task_mean']:.1%} |",
         f"| median time of a successful episode | {summary['median_s_success']} s |",
         f"| mean model calls of a successful episode | {summary['mean_calls_success']} |", "",
         "## Why actionable episodes failed\n", "| category | episodes |", "|---|---|"]
    L += [f"| {c} | {n} |" for c, n in summary["categories"] if c != "success"]
    L += ["", "## Per task\n", "| task | success | failures | example trace |", "|---|---|---|---|"]
    for t, v in sorted(by_task.items(), key=lambda kv: (kv[0] in NEEDS_COORDINATES, rate(kv[1]), kv[0])):
        fails = "; ".join(f"{c} ×{n}" for c, n in Counter(r["category"] for r in v if not r["success"]).items())
        ex = next((r for r in v if not r["success"]), v[0])["episode"]
        tag = " (coords)" if t in NEEDS_COORDINATES else ""
        L.append(f"| {t}{tag} | {sum(r['success'] for r in v)}/{len(v)} | {fails} | [{ex}](traces/{ex}.md) |")
    (out / "SUMMARY.md").write_text("\n".join(L) + "\n")
    return summary


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preset", default="", help="llama.cpp preset to launch (see jev.serve_model --list)")
    ap.add_argument("--llm", default="llamacpp")
    ap.add_argument("--model-name", default="")
    ap.add_argument("--tasks", default="all")
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--max-steps", type=int, default=8)
    ap.add_argument("--timeout", type=float, default=120.0)
    ap.add_argument("--out", default="")
    ap.add_argument("--fresh", action="store_true", help="ignore episodes already in episodes.jsonl")
    ap.add_argument("-v", action="store_true")
    args = ap.parse_args()
    if not (MINIWOB / "core" / "core.js").exists():
        raise SystemExit(f"MiniWoB++ not found at {MINIWOB}; clone https://github.com/Farama-Foundation/miniwob-plusplus "
                         "next to this repo or set MINIWOB_DIR to its miniwob/html folder")
    model = args.model_name or args.preset or args.llm
    out = Path(args.out or ROOT / "results" / "miniwob" / model.replace(":", "_"))
    (out / "traces").mkdir(parents=True, exist_ok=True)
    (out / "traces" / "SYSTEM_PROMPT.md").write_text("# System prompt (identical for every step)\n\n```\n" + SYSTEM_BATCH + "```\n")
    log = out / "episodes.jsonl"
    if args.fresh and log.exists():
        log.unlink()
    rows = [json.loads(l) for l in log.read_text().splitlines()] if log.exists() else []
    seen = {r["episode"] for r in rows}

    serve()
    server = None
    if args.preset:
        (ROOT / "results" / "logs").mkdir(parents=True, exist_ok=True)
        server = serve_model.start(args.preset, log=ROOT / "results" / "logs" / f"llama-{args.preset}.log")
    llm = make_llm(args.llm)
    await llm.warm()
    tasks = all_tasks() if args.tasks == "all" else args.tasks.split(",")
    todo = [(t, s) for s in range(args.seeds) for t in tasks if f"{t}__s{s}" not in seen]
    print(f"{len(todo)} episodes to run ({len(seen)} already logged) -> {out}")
    t_start = time.perf_counter()
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True)
            for i, (t, s) in enumerate(todo):
                try:
                    r = await run_episode(browser, llm, t, s, out, args.max_steps, args.timeout)
                except Exception as ex:  # page failed to load etc.: log it and move on
                    r = {"episode": f"{t}__s{s}", "task": t, "seed": s, "instruction": "", "success": False,
                         "needs_coordinates": t in NEEDS_COORDINATES, "raw_reward": None, "env_done": False,
                         "env_reason": None, "wall_ms": 0, "error": f"{type(ex).__name__}: {str(ex)[:300]}",
                         "start_elements": -1, "status": "crash", "reason": "harness error", "trace": [],
                         "category": "crash", "llm_calls": None, "actions": []}
                rows.append(r)
                with log.open("a") as f:
                    f.write(json.dumps(r) + "\n")
                el = time.perf_counter() - t_start
                print(f"[{i+1}/{len(todo)} {el/60:.0f}m] {r['episode']}: {'OK ' if r['success'] else 'FAIL'} "
                      f"{r['wall_ms']/1000:.1f}s calls={r.get('llm_calls')} {r['category'][:50]}", flush=True)
                if args.v:
                    print("    ", r["instruction"])
                    for a in r.get("actions", []):
                        print("      ", a[:150])
            await browser.close()
    finally:
        await llm.aclose()
        if server:
            serve_model.stop(server)
        if rows:
            s = write_summary(out, rows, model)
            print(json.dumps({k: v for k, v in s.items() if k != "per_task"}, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
