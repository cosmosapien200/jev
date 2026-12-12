"""Skill cache: remember successful action sequences, replay them with zero inference.

A skill is keyed by (site path, task template). Quoted literals in the task become
slots, so `Send "hi" to "Bob"` and `Send "yo" to "Ann"` share one skill. Each step
stores the *semantic key* of its element (role, name, context) with slot placeholders,
so replay works even though element ids differ between page loads.

A task can have several remembered paths ("variants"), e.g. one that clicks a contact
that is visible and one that searches for it first. Up to MAX_VARIANTS are kept, the
most recently successful first.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urlparse

MAX_VARIANTS = 3
_Q = re.compile(r'"([^"]+)"|“([^”]+)”')


def template(task: str) -> tuple[str, list[str]]:
    vals = []

    def sub(m):
        vals.append(m.group(1) or m.group(2))
        return "{%d}" % (len(vals) - 1)
    return _Q.sub(sub, task).strip().lower(), vals


def _slotify(s: str, vals: list[str]) -> str:
    for i, v in sorted(enumerate(vals), key=lambda x: -len(x[1])):
        if v and v in s:
            s = s.replace(v, "{%d}" % i)
    return s


def _fill(s: str, vals: list[str]) -> str:
    for i, v in enumerate(vals):
        s = s.replace("{%d}" % i, v)
    return s


def site_key(url: str) -> str:
    u = urlparse(url)
    return f"{u.netloc}{u.path}"


class SkillCache:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else None
        self.skills: dict[str, dict] = {}
        if self.path and self.path.exists():
            self.skills = json.loads(self.path.read_text())

    def _k(self, url, task):
        tpl, _ = template(task)
        return f"{site_key(url)}::{tpl}"

    def is_enabled(self, url: str, task: str) -> bool:
        key = self._k(url, task)
        return self.skills.get("__jev_meta__", {}).get(key, {}).get("enabled", True)

    def _variants(self, key: str) -> list[list[dict]]:
        sk = self.skills.get(key)
        if not sk:
            return []
        return [v["steps"] for v in sk["variants"]] if "variants" in sk else [sk["steps"]]  # old format

    def list_entries(self) -> list[dict]:
        meta = self.skills.get("__jev_meta__", {})
        rows = []
        for key, value in self.skills.items():
            if key == "__jev_meta__":
                continue
            info = meta.get(key, {})
            variants = self._variants(key)
            rows.append({"key": key, "name": info.get("name", key.split("::", 1)[-1]),
                         "enabled": info.get("enabled", True), "variants": len(variants),
                         "steps": variants[0] if variants else [],
                         "parameters": list(dict.fromkeys(re.findall(r"\{\d+\}", key.split("::", 1)[-1]))),
                         "page": key.split("::", 1)[0].split("/sites/", 1)[-1]})
        return rows

    def rename(self, key: str, name: str) -> None:
        if key not in self.skills or key == "__jev_meta__":
            raise KeyError("unknown skill")
        meta = self.skills.setdefault("__jev_meta__", {})
        meta.setdefault(key, {})["name"] = name.strip()[:100]
        self._persist()

    def set_enabled(self, key: str, enabled: bool) -> None:
        if key not in self.skills or key == "__jev_meta__":
            raise KeyError("unknown skill")
        meta = self.skills.setdefault("__jev_meta__", {})
        meta.setdefault(key, {})["enabled"] = bool(enabled)
        self._persist()

    def delete(self, key: str) -> None:
        if key not in self.skills or key == "__jev_meta__":
            raise KeyError("unknown skill")
        del self.skills[key]
        self.skills.get("__jev_meta__", {}).pop(key, None)
        self._persist()

    def _persist(self):
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.skills, indent=1), encoding="utf-8")

    def lookup_all(self, url: str, task: str) -> list[list[dict]]:
        """Every remembered path for this task, most recently successful first, values filled in."""
        key = self._k(url, task)
        if not self.is_enabled(url, task):
            return []
        _, vals = template(task)
        out = []
        for raw in self._variants(key):
            steps = []
            for s in raw:
                st = {"op": s["op"], "value": _fill(s.get("value", ""), vals)}
                if s.get("key"):
                    role, name, ctx = s["key"]
                    st["key"] = (role, _fill(name, vals), _fill(ctx, vals))
                steps.append(st)
            out.append(steps)
        return out

    def lookup(self, url: str, task: str) -> list[dict] | None:
        v = self.lookup_all(url, task)
        return v[0] if v else None

    def _save(self, key: str, variants: list[list[dict]]):
        self.skills[key] = {"variants": [{"steps": v} for v in variants[:MAX_VARIANTS]]}
        self._persist()

    def promote(self, url: str, task: str, index: int):
        """Variant `index` just worked: try it first next time."""
        key = self._k(url, task)
        vs = self._variants(key)
        if 0 < index < len(vs):
            self._save(key, [vs[index]] + vs[:index] + vs[index + 1:])

    def store(self, url: str, task: str, steps: list[dict]):
        _, vals = template(task)
        rec = []
        for s in steps:
            r = {"op": s["op"], "value": _slotify(str(s.get("value", "")), vals)}
            if s.get("key"):
                role, name, ctx = s["key"]
                c = _slotify(ctx or "", vals)
                slots = re.findall(r"\{\d+\}", c)
                # context that mentions a parameter (e.g. "row: {0} | dan@acme.io") must not
                # carry the rest of the old row along: keep just the parameter
                r["key"] = [role, _slotify(name, vals), " ".join(slots) if slots else c]
            rec.append(r)
        key = self._k(url, task)
        self._save(key, [rec] + [v for v in self._variants(key) if v != rec])
