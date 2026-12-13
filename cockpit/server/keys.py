"""Rotating API-key pool for the captain's provider (several free-tier Groq keys, say).

Keys come from the environment: `<ENV>S` (comma-separated, e.g. GROQ_API_KEYS) plus `<ENV>` (GROQ_API_KEY), deduped.
Each request takes the key that has rested longest among those not cooling down, so the per-minute limits of all
keys add up. When a key is refused:
  - 429 per minute  -> that key rests for the time the provider asks (a few seconds), the next key is used at once;
  - 429 per day     -> that key rests until its daily quota is back (per model: each model has its own quota);
  - 401 / 403       -> that key is dropped until the cockpit restarts.
Only when every key is out does the provider count as unavailable. Cooldowns survive restarts in
state/keypool.json, stored under a short hash of each key (the keys themselves are never written anywhere).
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

_FILE = Path(__file__).resolve().parent.parent / "state" / "keypool.json"


def _hid(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()[:10]


def keys_for(env: str | None) -> list[str]:
    if not env:
        return []
    out: list[str] = []
    for k in (os.environ.get(env + "S", "").split(",") + [os.environ.get(env, "")]):
        k = k.strip().strip("\"'")
        if k and k not in out:
            out.append(k)
    return out


class KeyPool:
    def __init__(self) -> None:
        # (key hash, model) -> (epoch seconds when usable again, "minute" | "day")
        self.rest: dict[tuple[str, str], tuple[float, str]] = {}
        self.dead: set[str] = set()
        self.last_used: dict[str, float] = {}
        try:
            for k, (t, why) in json.loads(_FILE.read_text()).items():
                h, m = k.split("|", 1)
                if t > time.time():
                    self.rest[(h, m)] = (t, why)
        except (OSError, ValueError):
            pass

    def _save(self) -> None:
        try:
            _FILE.parent.mkdir(parents=True, exist_ok=True)
            _FILE.write_text(json.dumps({f"{h}|{m}": v for (h, m), v in self.rest.items() if v[1] == "day"}))
        except OSError:
            pass

    def _ready(self, key: str, model: str, now: float) -> bool:
        h = _hid(key)
        if h in self.dead:
            return False
        r = self.rest.get((h, model))
        return not r or r[0] <= now

    def pick(self, env: str | None, model: str) -> str | None:
        """The usable key that has rested longest, or None when every key is resting or dropped."""
        now = time.time()
        ready = [k for k in keys_for(env) if self._ready(k, model, now)]
        if not ready:
            return None
        k = min(ready, key=lambda x: self.last_used.get(_hid(x), 0.0))
        self.last_used[_hid(k)] = now
        return k

    def refused(self, key: str, model: str, status: int, seconds: float, daily: bool) -> None:
        h = _hid(key)
        if status in (401, 403):
            self.dead.add(h)
            return
        self.rest[(h, model)] = (time.time() + max(1.0, seconds), "day" if daily else "minute")
        if daily:
            self._save()

    def status(self, env: str | None, model: str) -> dict:
        """{"total", "ready", "out_today", "back_in_s"}: back_in_s = seconds until the first resting key is back."""
        now = time.time()
        ks = keys_for(env)
        hs = [_hid(k) for k in ks]
        live = [h for h in hs if h not in self.dead]
        resting = [self.rest[(h, model)] for h in live if (h, model) in self.rest and self.rest[(h, model)][0] > now]
        return {"total": len(live), "ready": len(live) - len(resting),
                "out_today": sum(1 for r in resting if r[1] == "day"),
                "back_in_s": round(min((r[0] - now for r in resting), default=0))}


POOL = KeyPool()
