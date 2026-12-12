"""Fly every demo-app task (jev/bench/demo_tasks.py) through a running cockpit and record the results.

    uv run --project ../jev --with websockets --with httpx python cockpit/scripts/demo_suite.py [--mode direct] [--only mail]

Each task runs as a normal cockpit flight (recorded in the logbook), scored by the task's own ground-truth checker.
Guard holds are approved automatically after 1 s (the run measures the pilot, not the human).
Writes cockpit/results/demo_suite.json, which curate.py turns into a scorecard tile.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import time
from pathlib import Path

import httpx
import websockets

BASE = "http://127.0.0.1:8777"
OUT = Path(__file__).resolve().parent.parent / "results" / "demo_suite.json"


async def fly(ws, c, body) -> dict:
    r = await c.post(f"{BASE}/api/run", json=body)
    if r.status_code != 200:
        return {"status": "refused", "reason": r.text[:160], "route": "none", "wall_ms": 0, "local_calls": 0}
    guard = None
    while True:
        ev = json.loads(await asyncio.wait_for(ws.recv(), 600))
        if ev["type"] == "guard":
            guard = ev.get("category") or "held"
            await asyncio.sleep(1.0)
            await c.post(f"{BASE}/api/confirm", json={"approve": True})
        if ev["type"] == "mission_end":
            return {**ev, "guard": guard}


async def main(mode: str, only: str | None, provider: str):
    async with httpx.AsyncClient(timeout=30) as c:
        st = (await c.get(f"{BASE}/api/state")).json()
    apps = [a for a in st["missions"]["apps"] if a.get("demo") and (not only or a["id"] == f"demo_{only}")]
    rows, t0 = [], time.time()
    async with websockets.connect(BASE.replace("http", "ws") + "/ws", max_size=2**25) as ws, httpx.AsyncClient(timeout=30) as c:
        await ws.recv()
        for a in apps:
            for m in a["missions"]:
                e = await fly(ws, c, {"mode": mode, "provider": provider, "mission": m["id"]})
                row = {"app": a["name"], "id": m["id"], "task": m["tpl"], "status": e.get("status"), "route": e.get("route"),
                       "wall_ms": e.get("wall_ms"), "local_calls": e.get("local_calls"), "frontier_tokens": e.get("frontier_tokens", 0),
                       "guard": e.get("guard"), "reason": (e.get("reason") or "")[:200], "flight": e.get("flight")}
                rows.append(row)
                print(f"{row['id']:34s} {row['status']:10s} {row['route'] or '':18s} {row['wall_ms']:6d}ms calls={row['local_calls']}", flush=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"mode": mode, "provider": provider if mode != "direct" else None,
                               "finished": time.strftime("%Y-%m-%d %H:%M"), "minutes": round((time.time() - t0) / 60, 1),
                               "rows": rows}, indent=1))
    ok = sum(r["status"] == "done" for r in rows)
    print(f"{ok}/{len(rows)} done -> {OUT}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default="direct", choices=["direct", "captain", "baseline"])
    ap.add_argument("--provider", default="groq20")
    ap.add_argument("--only", help="mail | shop | chat | travel")
    a = ap.parse_args()
    asyncio.run(main(a.mode, a.only, a.provider))
