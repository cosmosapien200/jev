"""Event bus: every event the cockpit shows goes through here.

The same events are (1) pushed to connected browsers over a websocket and (2) written to the
current flight's .jsonl file, so a recorded flight replays exactly what was seen live.
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from pathlib import Path

FLIGHTS = Path(__file__).resolve().parent.parent / "flights"


class Bus:
    def __init__(self):
        self.subs: set[asyncio.Queue] = set()
        self.flight: dict | None = None      # {"id", "file", "t0", "meta"}
        self.last_frame: dict | None = None
        self._last_rec_frame = 0.0

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=400)
        self.subs.add(q)
        return q

    def unsubscribe(self, q):
        self.subs.discard(q)

    def emit(self, type_: str, **data):
        now = time.time()
        ev = {"type": type_, "ts": round(now * 1000)}
        if self.flight:
            ev["t"] = round((now - self.flight["t0"]) * 1000)
            ev["flight"] = self.flight["id"]
        ev.update(data)
        if type_ == "frame":
            self.last_frame = ev
        for q in list(self.subs):
            if q.full():
                # slow client: drop frames first, never the semantic events
                if type_ == "frame":
                    continue
                try:
                    while True:
                        q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            q.put_nowait(ev)
        self._record(ev, now)
        return ev

    # ------------------------------------------------------------------ flight recorder
    def start_flight(self, meta: dict) -> str:
        FLIGHTS.mkdir(parents=True, exist_ok=True)
        slug = re.sub(r"[^a-z0-9]+", "-", (meta.get("title") or meta.get("task") or "flight").lower()).strip("-")[:40]
        fid = time.strftime("%Y%m%d-%H%M%S") + "-" + slug
        self.flight = {"id": fid, "file": (FLIGHTS / f"{fid}.jsonl").open("w"), "t0": time.time(), "meta": meta}
        self._last_rec_frame = 0.0
        self.emit("mission_start", **meta)
        if self.last_frame:  # the replay must open on a picture of the page
            self._write({**self.last_frame, "t": 0, "flight": fid})
        return fid

    def end_flight(self, **metrics):
        if not self.flight:
            return
        self.emit("mission_end", **metrics)
        f = self.flight
        f["file"].close()
        idx = FLIGHTS / "index.json"
        try:
            items = json.loads(idx.read_text()) if idx.exists() else []
        except json.JSONDecodeError:
            items = []
        items = [i for i in items if i["id"] != f["id"]]
        items.insert(0, {"id": f["id"], **{k: v for k, v in f["meta"].items() if k in ("title", "task", "mode", "site", "app")},
                         "status": metrics.get("status"), "route": metrics.get("route"),
                         "ms": metrics.get("wall_ms"), "local_calls": metrics.get("local_calls"),
                         "frontier_tokens": metrics.get("frontier_tokens"), "recorded": time.strftime("%Y-%m-%d %H:%M")})
        idx.write_text(json.dumps(items, indent=1))
        self.flight = None

    def _record(self, ev: dict, now: float):
        if not self.flight:
            return
        if ev["type"] == "frame":
            # frames are the bulk of a recording: keep at most ~5 per second
            if now - self._last_rec_frame < 0.2:
                return
            self._last_rec_frame = now
        self._write(ev)

    def _write(self, ev: dict):
        try:
            self.flight["file"].write(json.dumps(ev, default=str) + "\n")
            self.flight["file"].flush()
        except (OSError, ValueError):
            pass


BUS = Bus()
