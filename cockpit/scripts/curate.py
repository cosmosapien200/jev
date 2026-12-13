"""Export recorded flights + benchmark numbers for the static (replay-only) Flight Deck.

    JEV_ROOT=../jev uv run --project $JEV_ROOT --with pillow python cockpit/scripts/curate.py [flight-id ...]

With no ids it picks, for each guided-flight step, the most recent successful recording of that step,
plus the most recent successful flight of every other mission. Frames are downscaled so the public
site stays light. Everything written goes to cockpit/web/public/ (bundled by `bun run build`).
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import sys
from pathlib import Path

COCKPIT = Path(__file__).resolve().parent.parent
JEV_ROOT = Path(os.environ.get("JEV_ROOT", COCKPIT.parent.parent / "jev")).resolve()
sys.path.insert(0, str(JEV_ROOT))
sys.path.insert(1, str(COCKPIT.parent))

from cockpit.server.skills_view import SkillsView  # noqa: E402

FLIGHTS = COCKPIT / "flights"
PUB = COCKPIT / "web" / "public"
OUT = PUB / "flights" / "curated"


def load(fid: str) -> list[dict]:
    return [json.loads(l) for l in (FLIGHTS / f"{fid}.jsonl").read_text().splitlines() if l.strip()]


def shrink(events: list[dict], width: int = 1024, fps: float = 4.0) -> list[dict]:
    try:
        from PIL import Image
    except ImportError:
        Image = None
    out, last_t = [], -1e9
    frames = [e for e in events if e["type"] == "frame"]
    keep_last = frames[-1] if frames else None
    # the frame seeded at t=0 shows whatever page the previous flight left behind: drop frames before the
    # flight's first navigation, so a replay never shows the wrong site under the right URL
    first_nav = next((e for e in events if e["type"] == "nav"), None)
    stale_until = first_nav["t"] if first_nav else -1
    for e in events:
        if e["type"] != "frame":
            out.append(e)
            continue
        t = e.get("t", 0)
        if t < stale_until and e is not keep_last:
            continue
        if t - last_t < 1000 / fps and e is not keep_last:
            continue
        last_t = t
        if Image:
            im = Image.open(io.BytesIO(base64.b64decode(e["jpeg"]))).convert("RGB")
            if im.width > width:
                im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=58, optimize=True)
            e = {**e, "jpeg": base64.b64encode(buf.getvalue()).decode(), "w": im.width, "h": im.height}
        out.append(e)
    # the box of each DOM action is in page pixels: keep the page size so the ring still lines up
    return out


def pick(index: list[dict], missions: dict, ids: list[str]) -> list[tuple[str, int | None]]:
    if ids:
        return [(i, None) for i in ids]
    chosen, seen = [], set()
    starts = {}
    for f in index:
        try:
            first = json.loads((FLIGHTS / f"{f['id']}.jsonl").open().readline())
        except (OSError, json.JSONDecodeError):
            continue
        starts[f["id"]] = first
    for step in range(len(missions["tour"])):
        for f in index:  # newest first
            s = starts.get(f["id"], {})
            if s.get("tour_step") == step and f.get("status") == "done":
                chosen.append((f["id"], step))
                seen.add(f["id"])
                break
    by_mission = set()
    demo_per_app: dict[str, int] = {}
    for f in index:
        s = starts.get(f["id"], {})
        key = (s.get("mission"), s.get("mode"), f.get("route"))
        # a failed run without JEV is part of the comparison: keep it
        ok = f.get("status") == "done" or s.get("mode") == "baseline"
        # the local 4B stand-in captain is for plumbing tests, not for the public comparison
        if f["id"] in seen or not ok or key in by_mission or s.get("tour_step") is not None or s.get("provider") == "local" and s.get("mode") != "direct":
            continue
        mission = s.get("mission") or ""
        if mission.startswith("demo:"):
            # demo apps have ~80 tasks: keep a few clean wins per app so the static site stays small
            app = mission.split(":", 1)[1].split("_")[0]
            if f.get("status") != "done" or (f.get("local_calls") or 0) > 4 or demo_per_app.get(app, 0) >= 4:
                continue
            demo_per_app[app] = demo_per_app.get(app, 0) + 1
        by_mission.add(key)
        chosen.append((f["id"], None))
    return chosen


def bench() -> dict:
    tiles, rows = [], []
    res = (JEV_ROOT / "RESULTS.md").read_text()
    conf = {}
    for m in re.finditer(r"^\| qwen3\.5-4b \| (.+?) \| (\d+)/(\d+) \| ([\d.]+) \| ([\d.]+) \| ([\d.]+) \| (\d+) \| (\d+) \|", res, re.M):
        conf[m.group(1)] = dict(ok=int(m.group(2)), n=int(m.group(3)), mean=float(m.group(4)), median=float(m.group(5)),
                                calls=float(m.group(6)), ptok=int(m.group(7)))
    get = lambda k: next((v for c, v in conf.items() if c.startswith(k)), None)  # noqa: E731
    conv, batch, cache, direct = get("conventional"), get("JEV batch"), get("JEV skill-cache"), get("JEV direct")
    if batch and conv:
        tiles.append({"value": f"{batch['ok']}/{batch['n']}", "label": "chores done by the 4B co-pilot", "color": "#22d3ee",
                      "sub": f"11 chores × 3 runs, ground-truth checked; a one-action-per-call loop: {conv['ok']}/{conv['n']}"})
        tiles.append({"value": f"−{100 - 100 * batch['ptok'] / conv['ptok']:.0f}%", "label": "prompt tokens per chore vs one-action loop",
                      "color": "#22d3ee", "sub": f"{batch['ptok']} vs {conv['ptok']}; {batch['calls']} vs {conv['calls']} model calls"})
    if cache:
        tiles.append({"value": f"{cache['median']} s", "label": "median chore on autopilot", "color": "#fbbf24",
                      "sub": f"{cache['ok']}/{cache['n']} replayed with new values; {cache['calls']} model calls per chore"})
    if direct:
        tiles.append({"value": f"{direct['ok']}/{direct['n']}", "label": "big-model semantic batches (jev_act)", "color": "#a78bfa",
                      "sub": f"median {direct['median']} s; local model only repairs wrong labels"})
    mw = JEV_ROOT / "results/miniwob/qwen3.5-4b_observer-v2/summary.json"
    mw0 = JEV_ROOT / "results/miniwob/qwen3.5-4b/summary.json"
    if mw.exists():
        a, b = json.loads(mw.read_text()), json.loads(mw0.read_text()) if mw0.exists() else {}
        tiles.append({"value": f"{a['success_actionable_episodes'] * 100:.1f}%", "label": "MiniWoB++ (public benchmark), actionable tasks",
                      "color": "#f472b6", "sub": f"{a['episodes']} episodes; up from {b.get('success_actionable_episodes', 0) * 100:.1f}% before observer v2"})
    # frontier model alone vs + JEV (no local model), public websites
    ac = JEV_ROOT / "results/agent_compare"
    for run in ("gemma-4-31b_v2", "gpt-oss-120b_v2"):
        f = ac / run / "episodes.jsonl"
        if not f.exists():
            continue
        eps = [json.loads(l) for l in f.read_text().splitlines() if l.strip()]
        arm = {}
        for a in ("baseline", "jev"):
            rs = [e for e in eps if e["arm"] == a and not e.get("infra_error")]
            if rs:
                arm[a] = dict(n=len(rs), ok=sum(e["success"] for e in rs), tok=sum(e["prompt_tokens"] + e["completion_tokens"] for e in rs) / len(rs),
                              calls=sum(e["tool_calls"] for e in rs) / len(rs))
        if "baseline" in arm and "jev" in arm:
            b_, j_ = arm["baseline"], arm["jev"]
            rows.append([eps[0]["model"], f"{b_['ok']}/{b_['n']}", f"{j_['ok']}/{j_['n']}", f"{b_['tok']:.0f}", f"{j_['tok']:.0f}",
                         f"{100 * (j_['tok'] / b_['tok'] - 1):+.0f}%"])
    table = {"title": "frontier model alone vs + JEV MCP, public websites", "cols": ["model", "alone ✓", "+JEV ✓", "tok alone", "tok +JEV", "Δ tokens"],
             "rows": rows, "note": "results/agent_compare: the same model, prompt, task and browser; only the MCP server differs. The local model was off "
                                   "in these runs (direct path only), so these savings come from reports and batching alone."} if rows else None
    ds = COCKPIT / "results" / "demo_suite.json"
    if ds.exists():  # measured in this cockpit by scripts/demo_suite.py
        d = json.loads(ds.read_text())
        drows = d["rows"]
        ok = sum(r["status"] == "done" for r in drows)
        apps = sorted({r["app"] for r in drows})
        per = ", ".join(f"{a} {sum(r['status'] == 'done' for r in drows if r['app'] == a)}/{sum(r['app'] == a for r in drows)}" for a in apps)
        who = "the 4B co-pilot alone (JEV direct)" if d["mode"] == "direct" else f"{d['mode']} ({d.get('provider')})"
        tiles.append({"value": f"{ok}/{len(drows)}", "label": f"realistic demo-app chores by {who}", "color": "#34d399",
                      "sub": f"scored by each app's saved state (ground truth); {per}; run {d['finished']}"})
    return {"tiles": tiles, "table": table}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    missions = json.loads((COCKPIT / "missions.json").read_text())
    index = json.loads((FLIGHTS / "index.json").read_text()) if (FLIGHTS / "index.json").exists() else []
    by_id = {f["id"]: f for f in index}
    for old in OUT.glob("*.jsonl"):
        old.unlink()
    items = []
    for fid, step in pick(index, missions, sys.argv[1:]):
        ev = shrink(load(fid))
        (OUT / f"{fid}.jsonl").write_text("\n".join(json.dumps(e) for e in ev) + "\n")
        start = next(e for e in ev if e["type"] == "mission_start")
        items.append({**by_id.get(fid, {"id": fid}), "tour_step": start.get("tour_step") if step is None else step,
                      "mission": start.get("mission"), "values": start.get("values")})
        print(f"  {fid}  step={items[-1]['tour_step']}  {(OUT / f'{fid}.jsonl').stat().st_size / 1e6:.1f} MB")
    items.sort(key=lambda i: (i["tour_step"] is None, i["tour_step"] if i["tour_step"] is not None else 0))
    (OUT / "index.json").write_text(json.dumps(items, indent=1))
    # the realistic demo apps (Mailpost, Basketly, Huddle…) come from jev/bench/demo_tasks.py, not missions.json:
    # add them too, listing only the chores that have a recording here, so every chore on the public site plays
    sys.path[:0] = [str(JEV_ROOT), str(COCKPIT / "server")]
    import demo_apps  # noqa: E402  (cockpit/server/demo_apps.py, read-only import of jev's demo tasks)
    recorded = {i["mission"] for i in items}
    for app in demo_apps.load()[0]:
        app["missions"] = [m for m in app["missions"] if m["id"] in recorded]
        if app["missions"]:
            missions["apps"].append(app)
    (OUT / "missions.json").write_text(json.dumps(missions, indent=1))
    ghosts = COCKPIT / "state" / "ghosts.json"
    g = json.loads(ghosts.read_text()) if ghosts.exists() else {}
    # older recordings have no api_wait_ms: recover it from the matching flight's captain_wait events
    for f in FLIGHTS.glob("*.jsonl"):
        start = end = None
        wait = 0.0
        for line in f.open():
            if '"frame"' in line[:30]:
                continue
            e = json.loads(line)
            if e["type"] == "mission_start":
                start = e
            elif e["type"] == "captain_wait":
                wait += e.get("seconds", 0) * 1000
            elif e["type"] == "mission_end":
                end = e
        if not (start and end) or start.get("mode") == "direct":
            continue
        r = g.get(start.get("mission"), {}).get(start.get("mode"))
        if r and r.get("wall_ms") == end.get("wall_ms") and not r.get("api_wait_ms"):
            r["api_wait_ms"] = round(wait)
            r["provider"] = r.get("provider") or start.get("provider")
    # captain numbers only count when a frontier model flew: the local stand-in captain is left out
    g = {m: {k: v for k, v in r.items() if k.startswith("direct") or v.get("provider", "local") != "local"} for m, r in g.items()}
    (OUT / "ghosts.json").write_text(json.dumps({m: r for m, r in g.items() if r}))
    (OUT / "skills.json").write_text(json.dumps(SkillsView(COCKPIT / "state" / "skills.json").view(), indent=1))
    (PUB / "bench.json").write_text(json.dumps(bench(), indent=1))
    print(f"wrote {len(items)} flights, bench.json, skills and ghosts to {PUB}")


if __name__ == "__main__":
    main()
