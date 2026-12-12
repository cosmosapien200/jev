"""Read-only view of JEV's skill cache file, shaped for the cockpit's Hangar panel.

Uses jev.skills (template, site_key, SkillCache) from JEV_ROOT without changing anything in it.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from jev.skills import SkillCache, site_key, template  # noqa: F401  (JEV_ROOT is first on sys.path)


def _step(s: dict) -> dict:
    k = s.get("key") or ["", "", ""]
    return {"op": s.get("op", ""), "role": k[0], "name": k[1], "ctx": k[2] if len(k) > 2 else "",
            "value": s.get("value", ""), "optional": bool(s.get("optional"))}


def _sig(s: dict) -> tuple:
    k = s.get("key") or ["", "", ""]
    return (s.get("op"), k[0], k[1], s.get("value", ""))


def common_prefix(a: list[dict], b: list[dict]) -> int:
    n = 0
    for x, y in zip(a, b):
        if _sig(x) != _sig(y):
            break
        n += 1
    return n


class SkillsView:
    def __init__(self, path: Path):
        self.path = path
        self.first_seen: dict[str, float] = {}

    def raw(self) -> dict:
        try:
            return json.loads(self.path.read_text()) if self.path.exists() else {}
        except (json.JSONDecodeError, OSError):
            return {}

    def view(self) -> list[dict]:
        out = []
        now = time.time()
        for key, sk in self.raw().items():
            page, _, tpl = key.partition("::")
            variants = sk.get("variants") or [{"steps": sk.get("steps", [])}]
            paths = []
            for i, v in enumerate(variants):
                sig = key + json.dumps(v["steps"], sort_keys=True)
                self.first_seen.setdefault(sig, now)
                branch_at = None
                if i > 0:
                    branch_at = common_prefix(variants[0]["steps"], v["steps"])
                paths.append({"steps": [_step(s) for s in v["steps"]], "wins": v.get("wins", 0), "fails": v.get("fails", 0),
                              "branch_at": branch_at, "learned": self.first_seen[sig]})
            app = page.split("/", 1)[1] if "/" in page else page
            out.append({"key": key, "page": page, "app": app.replace("sites/", "").replace(".html", ""),
                        "template": tpl, "paths": paths})
        return out

    def predict(self, url: str, task: str) -> list[list[dict]]:
        """The remembered paths the autopilot would try for this task, values filled in."""
        sc = SkillCache(self.path)
        try:
            return [[{"op": s["op"], "role": (s.get("key") or ("", "", ""))[0], "name": (s.get("key") or ("", "", ""))[1],
                      "value": s.get("value", ""), "optional": bool(s.get("optional"))} for s in steps]
                    for steps in sc.lookup_all(url, task, None)]
        except Exception:  # noqa: BLE001
            return []

    def forget(self, key: str | None = None):
        d = self.raw()
        if key:
            d.pop(key, None)
        else:
            d = {}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(d, indent=1))

    @staticmethod
    def diff(before: list[dict], after: list[dict]) -> list[dict]:
        """What changed in the hangar during a mission: a new skill, a new branch, a win, a dropped path."""
        b = {s["key"]: s for s in before}
        changes = []
        for s in after:
            old = b.get(s["key"])
            if not old:
                changes.append({"kind": "learned", "key": s["key"], "template": s["template"], "app": s["app"], "path": 0,
                                "steps": len(s["paths"][0]["steps"]) if s["paths"] else 0})
                continue
            old_sigs = [json.dumps(p["steps"], sort_keys=True) for p in old["paths"]]
            for i, p in enumerate(s["paths"]):
                sig = json.dumps(p["steps"], sort_keys=True)
                if sig not in old_sigs:
                    # a new path: where does it leave the path it grew from?
                    bp = max((common_prefix(_unstep(op["steps"]), _unstep(p["steps"])) for op in old["paths"]), default=0)
                    changes.append({"kind": "branched", "key": s["key"], "template": s["template"], "app": s["app"],
                                    "path": i, "branch_at": bp, "steps": len(p["steps"])})
                else:
                    op = old["paths"][old_sigs.index(sig)]
                    if p["wins"] > op["wins"]:
                        changes.append({"kind": "win", "key": s["key"], "template": s["template"], "app": s["app"], "path": i})
                    if p["fails"] > op["fails"]:
                        changes.append({"kind": "fail", "key": s["key"], "template": s["template"], "app": s["app"], "path": i})
            new_sigs = [json.dumps(p["steps"], sort_keys=True) for p in s["paths"]]
            for j, sig in enumerate(old_sigs):
                if sig not in new_sigs:
                    changes.append({"kind": "dropped", "key": s["key"], "template": s["template"], "app": s["app"], "path": j})
        return changes


def _unstep(steps: list[dict]) -> list[dict]:
    return [{"op": s["op"], "key": [s["role"], s["name"], s.get("ctx", "")], "value": s["value"]} for s in steps]
