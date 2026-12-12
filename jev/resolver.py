"""Semantic target resolution: `button "Send"` / {"role","name","near"} -> element id.

This is what lets a big model write a whole batch of actions *without* element ids
(and so without first reading the page), and what lets cached skills replay on a
re-rendered page. Returns a unique match or an ambiguity report with candidates.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .observer import Snapshot, _tokens

_TARGET = re.compile(r'^\s*(?:(?P<role>[a-z]+)\s+)?["\'“](?P<name>.+?)["\'”]\s*(?:(?:near|in|@)\s+["\'“]?(?P<near>.+?)["\'”]?)?\s*$', re.I)

ROLE_ALIASES = {
    "input": "textbox", "field": "textbox", "text": "textbox", "textarea": "textbox",
    "search": "searchbox", "dropdown": "combobox", "select": "combobox", "toggle": "switch",
    "a": "link", "btn": "button", "tickbox": "checkbox", "item": "menuitem",
}
ROLE_FAMILY = {
    "textbox": {"textbox", "searchbox", "combobox"},
    "searchbox": {"searchbox", "textbox", "combobox"},
    "button": {"button", "link", "menuitem", "tab", "option"},
    "link": {"link", "button", "menuitem", "tab"},
    "checkbox": {"checkbox", "switch", "menuitemcheckbox"},
    "switch": {"switch", "checkbox"},
    "combobox": {"combobox", "listbox", "textbox", "button"},
    "option": {"option", "menuitem", "menuitemradio", "button", "radio", "link"},
    "menuitem": {"menuitem", "option", "button", "link"},
    "radio": {"radio", "menuitemradio", "option"},
    "tab": {"tab", "button", "link"},
}


@dataclass
class Target:
    role: str | None
    name: str
    near: str | None = None

    @classmethod
    def parse(cls, t) -> "Target":
        if isinstance(t, dict):
            r = t.get("role")
            return cls(ROLE_ALIASES.get(r, r) if r else None, t.get("name", ""), t.get("near"))
        m = _TARGET.match(t)
        if m:
            r = (m.group("role") or "").lower() or None
            return cls(ROLE_ALIASES.get(r, r) if r else None, m.group("name"), m.group("near"))
        # bare text: maybe "role text"
        parts = t.strip().split(None, 1)
        if len(parts) == 2 and (parts[0].lower() in ROLE_FAMILY or parts[0].lower() in ROLE_ALIASES):
            r = parts[0].lower()
            return cls(ROLE_ALIASES.get(r, r), parts[1].strip('"\''), None)
        return cls(None, t.strip().strip('"\''), None)

    def __str__(self):
        s = f'{self.role + " " if self.role else ""}"{self.name}"'
        return s + (f' near "{self.near}"' if self.near else "")


@dataclass
class Resolution:
    id: str | None
    score: float
    candidates: list[tuple[float, dict]]
    reason: str = ""


def _score(e: dict, t: Target) -> float:
    name = (e["name"] or "").lower().strip()
    want = t.name.lower().strip()
    if not want:
        s = 0.0
    elif name == want:
        s = 10.0
    elif (name.startswith(want) and len(want) > 2) or (want.startswith(name) and len(name) > 2):
        s = 7.0
    elif want in name:
        s = 6.0
    else:
        wt, nt = _tokens(want), _tokens(name)
        frac = len(wt & nt) / max(1, len(wt)) if wt else 0.0
        # all target words present: a decent match. Only some: much weaker, so that e.g.
        # "Omar Wu" never resolves to "Dan Wu" just because they share a word.
        s = 4.0 if frac == 1 else max(0.0, 4.0 * frac - 1.0)
        # value / options match (e.g. a select whose option is wanted)
        opts = [o.lower() for o in (e.get("state") or {}).get("options", [])]
        if want in opts:
            s = max(s, 3.0)
    if s <= 0:
        return 0.0
    if t.role:
        if e["role"] == t.role:
            s += 3.0
        elif e["role"] in ROLE_FAMILY.get(t.role, {t.role}):
            s += 1.0
        else:
            s -= 4.0
    if t.near:
        ctx = (e.get("ctx") or "").lower()
        nt = _tokens(t.near)
        if t.near.lower() in ctx:
            s += 5.0
        elif nt and nt & _tokens(ctx):
            s += 4.0 * len(nt & _tokens(ctx)) / len(nt)
        else:
            s -= 3.0
    st = e.get("state") or {}
    if st.get("disabled"):
        s -= 1.0
    if not e.get("inView", True):
        s -= 0.2
    return s


def resolve(snap: Snapshot, target, min_score: float = 5.0, margin: float = 1.5) -> Resolution:
    t = target if isinstance(target, Target) else Target.parse(target)
    scored = sorted(((s, e) for e in snap.elements if (s := _score(e, t)) > 0), key=lambda x: -x[0])
    if not scored:
        return Resolution(None, 0, [], f"no element matches {t}")
    best = scored[0]
    if best[0] < min_score:
        return Resolution(None, best[0], scored[:5], f"weak match for {t}")
    if len(scored) > 1 and best[0] - scored[1][0] < margin:
        # tie between identical-looking elements: ambiguous unless `near` given
        return Resolution(None, best[0], scored[:5], f"ambiguous {t}: {len([s for s in scored if best[0]-s[0] < margin])} candidates")
    return Resolution(best[1]["id"], best[0], scored[:5])


def resolve_key(snap: Snapshot, key: tuple) -> str | None:
    """Exact semantic-key lookup (role, name, ctx) used for skill replay."""
    role, name, ctx = key
    exact = [e for e in snap.elements if (e["role"], e["name"], e.get("ctx", "")) == key]
    if len(exact) == 1:
        return exact[0]["id"]
    # The context may legitimately differ between runs (another row, a different card), but the
    # element's name must not: a remembered step never falls back to a similar-looking element.
    norm = lambda x: " ".join((x or "").lower().split())
    same = [e for e in snap.elements if norm(e["name"]) == norm(name)
            and (e["role"] == role or e["role"] in ROLE_FAMILY.get(role, {role}))]
    if len(same) == 1:
        return same[0]["id"]
    if len(same) > 1 and ctx:
        r = resolve(Snapshot(snap.url, snap.title, same, [], {}), Target(role, name, ctx))
        return r.id
    return None
