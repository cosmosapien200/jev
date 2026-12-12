"""Skill cache: remember successful action sequences, replay them with zero inference.

Which page a skill belongs to
  A skill is keyed by (page, task template). The page is host + normalised path + hash route
  (`/app/#/settings` and `/app/#/users` are different pages; `/` and `/index.html` are the same).
  The query string is ignored (it is usually session noise: `?tip=1`, `?utm=...`).
  Because one URL can show different screens (single-page apps, tabs, a logged-out view), every
  remembered path also stores a *fingerprint* of the screen it was learned on: the page title and
  its headings. A path is only replayed when the current screen matches that fingerprint, so the
  same words on a different screen go to the model instead of replaying the wrong clicks.

Task templates
  Quoted literals in the task become slots, so `Send "hi" to "Bob"` and `Send "yo" to "Ann"`
  share one skill. Each step stores the *semantic key* of its element (role, name, context) with
  slot placeholders, so replay works although element ids differ between page loads.

Several paths, and forgetting bad ones
  A task can have up to MAX_VARIANTS remembered paths (e.g. "click the contact" and "search, then
  click"), the most recently successful first. Each path counts its consecutive failed replays; a
  failed path moves behind the others, and after MAX_FAILS failures in a row it is deleted. A
  success resets the count. (The engine always falls back to the model when a replay fails.)
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urlparse

MAX_VARIANTS = 3
MAX_FAILS = 2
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
    """Page identity: host + normalised path + hash route. Query string ignored."""
    u = urlparse(url)
    host = (u.hostname or "").lower() + (f":{u.port}" if u.port else "")
    path = re.sub(r"/(index|default)\.(html?|php|aspx?)$", "/", u.path or "/")
    path = path.rstrip("/") or "/"
    frag = u.fragment if u.fragment.startswith(("/", "!")) else ""  # "#/route" or "#!/route", not "#section"
    return f"{host}{path}" + (f"#{frag}" if frag else "")


def fingerprint(snap, task: str = "") -> dict:
    """What screen this is: title + headings (minus anything that names a task value)."""
    if snap is None:
        return {}
    _, vals = template(task)
    heads = []
    for t in getattr(snap, "texts", []) or []:
        if t.startswith("# ") and not any(v.lower() in t.lower() for v in vals if v):
            h = t[2:].strip().lower()
            if h and h not in heads:
                heads.append(h)
    return {"title": (getattr(snap, "title", "") or "").strip().lower(), "heads": heads[:12]}


def same_screen(stored: dict | None, now: dict | None) -> bool:
    """A path learned on `stored` may replay on `now`. Missing data never blocks (old skills)."""
    if not stored or not now:
        return True
    if stored.get("title", "") != now.get("title", ""):
        return False
    a, b = set(stored.get("heads", [])), set(now.get("heads", []))
    if not a or not b:
        return True
    return len(a & b) / min(len(a), len(b)) >= 0.5  # a popup adds headings; a different screen replaces them


class SkillCache:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else None
        self.skills: dict[str, dict] = {}
        if self.path and self.path.exists():
            try:
                self.skills = json.loads(self.path.read_text())
            except (json.JSONDecodeError, OSError):
                self.skills = {}  # a corrupt cache file must never break a task: start empty

    def _k(self, url, task):
        tpl, _ = template(task)
        return f"{site_key(url)}::{tpl}"

    def _records(self, key: str) -> list[dict]:
        sk = self.skills.get(key)
        if not sk:
            return []
        if "variants" in sk:
            return [dict(v) for v in sk["variants"]]
        return [{"steps": sk["steps"]}]  # old single-path format

    def _write(self):
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.skills, indent=1))
            tmp.replace(self.path)  # atomic: a crash mid-write can't leave half a file

    def _save(self, key: str, records: list[dict]):
        if records:
            self.skills[key] = {"variants": records[:MAX_VARIANTS]}
        else:
            self.skills.pop(key, None)
        self._write()

    @staticmethod
    def _filled(raw: list[dict], vals: list[str]) -> list[dict]:
        steps = []
        for s in raw:
            st = {"op": s["op"], "value": _fill(s.get("value", ""), vals)}
            if s.get("key"):
                role, name, ctx = s["key"]
                st["key"] = (role, _fill(name, vals), _fill(ctx, vals))
            steps.append(st)
        return steps

    def candidates(self, url: str, task: str, screen: dict | None = None) -> list[tuple[int, list[dict]]]:
        """(index, steps) of every remembered path for this page and task whose screen matches,
        most recently successful first, values filled in."""
        _, vals = template(task)
        return [(i, self._filled(r["steps"], vals)) for i, r in enumerate(self._records(self._k(url, task)))
                if same_screen(r.get("page"), screen)]

    def lookup_all(self, url: str, task: str, screen: dict | None = None) -> list[list[dict]]:
        return [steps for _, steps in self.candidates(url, task, screen)]

    def lookup(self, url: str, task: str, screen: dict | None = None) -> list[dict] | None:
        v = self.lookup_all(url, task, screen)
        return v[0] if v else None

    def record(self, url: str, task: str, won: int | None = None, failed: list[int] = ()):
        """Outcome of one replay round: path `won` worked (goes first, failure count reset);
        paths in `failed` did not (move behind the others; deleted after MAX_FAILS in a row)."""
        key = self._k(url, task)
        recs = self._records(key)
        if not recs:
            return
        failed = [i for i in failed if 0 <= i < len(recs) and i != won]
        for i in failed:
            recs[i]["fails"] = recs[i].get("fails", 0) + 1
        first = []
        if won is not None and 0 <= won < len(recs):
            recs[won]["fails"] = 0
            recs[won]["wins"] = recs[won].get("wins", 0) + 1
            first = [recs[won]]
        ok = [r for i, r in enumerate(recs) if i != won and i not in failed]
        bad = [recs[i] for i in failed if recs[i]["fails"] < MAX_FAILS]
        self._save(key, first + ok + bad)

    def promote(self, url: str, task: str, index: int):
        self.record(url, task, won=index)

    def store(self, url: str, task: str, steps: list[dict], screen: dict | None = None):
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
        new = {"steps": rec, "fails": 0, "wins": 0}
        if screen:
            new["page"] = screen
        self._save(key, [new] + [r for r in self._records(key) if r["steps"] != rec])

    def forget(self, url: str, task: str | None = None) -> int:
        """Drop the skills of one page (optionally one task). Returns how many were removed."""
        prefix = f"{site_key(url)}::"
        keys = [k for k in self.skills if (k == self._k(url, task) if task else k.startswith(prefix))]
        for k in keys:
            del self.skills[k]
        self._write()
        return len(keys)
