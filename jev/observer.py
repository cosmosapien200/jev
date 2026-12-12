"""Browser Observer + Context Compressor.

One `page.evaluate()` returns every visible interactive element with role, accessible
name, disambiguating context (table row, card heading, dialog, fieldset) and state.
`render()` turns it into a compact line format (far fewer tokens than JSON or an AX tree)
and optionally keeps only the elements most relevant to the task.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from pathlib import Path

_JS = (Path(__file__).parent / "snapshot.js").read_text()
_HOOKS = (Path(__file__).parent / "hooks.js").read_text()

_WORD = re.compile(r"[a-z0-9]+")
_STOP = set("the a an to of and or in on for with into at by is it this that be as from your my me please then".split())


@dataclass
class Snapshot:
    url: str
    title: str
    elements: list[dict]
    texts: list[str]
    scroll: dict
    doc: str = ""          # per-document token: ids are only valid within one document
    content: list[str] = field(default_factory=list)  # visible non-interactive text, one entry per block
    ms: float = 0.0
    by_id: dict = field(default_factory=dict)

    def __post_init__(self):
        self.by_id = {e["id"]: e for e in self.elements}

    def key(self, el: dict) -> tuple:
        """Semantic identity of an element (for cache replay / diffing)."""
        return (el["role"], el["name"], el.get("ctx", ""))


async def instrument(target) -> None:
    """Register the init script that marks JS-clickable elements (see hooks.js). Call it on a browser
    context (or page) BEFORE navigating; pages opened without it still work, with fewer such elements."""
    await target.add_init_script(_HOOKS)


async def observe(page, frames: bool = True) -> Snapshot:
    t0 = time.perf_counter()
    raw = await page.evaluate(_JS, {})
    if frames:
        # same-origin + cross-origin child frames: Playwright can evaluate in each frame.
        for i, fr in enumerate(page.frames[1:], 1):
            try:
                sub = await fr.evaluate(_JS, {})
            except Exception:
                continue
            for e in sub["elements"]:
                e["id"] = f"f{i}{e['id']}"
                e["frame"] = i
                e["ctx"] = (e.get("ctx", "") + f"; frame: {fr.name or fr.url[:40]}").strip("; ")
            raw["elements"].extend(sub["elements"])
            raw.setdefault("content", []).extend(sub.get("content", []))
    snap = Snapshot(raw["url"], raw["title"], raw["elements"], raw["texts"], raw["scroll"], raw.get("doc", ""),
                    content=raw.get("content", []))
    snap.ms = (time.perf_counter() - t0) * 1000
    return snap


def _fmt_el(e: dict) -> str:
    s = f'[{e["id"]}] {e["role"]} "{e["name"]}"'
    st = e.get("state") or {}
    flags = []
    for k in ("checked", "expanded", "selected", "disabled"):
        if k in st:
            v = st[k]
            flags.append(k if v is True else f"not {k}" if v is False else f"{k}={v}")
    if "value" in st:
        flags.append(f'value="{st["value"]}"')
    if "type" in st:
        flags.append(f'type={st["type"]}')
    if "options" in st:
        flags.append("options=" + "|".join(st["options"]))
    if flags:
        s += " (" + ", ".join(flags) + ")"
    if e.get("ctx"):
        s += f" <{e['ctx']}>"
    return s


def _tokens(s: str) -> set[str]:
    return {w for w in _WORD.findall(s.lower()) if w not in _STOP and len(w) > 1}


def relevance(e: dict, q: set[str]) -> float:
    text = f'{e["name"]} {e.get("ctx","")} {" ".join((e.get("state") or {}).get("options", []))}'
    t = _tokens(text)
    score = len(t & q) * 3.0
    # partial matches (prefix) catch plurals / stems
    for w in q:
        if len(w) > 3 and any(x.startswith(w[:4]) for x in t):
            score += 1.0
    if e["role"] in ("textbox", "searchbox", "combobox"):
        score += 1.5  # inputs are usually needed
    if e["role"] == "button" and _tokens(e["name"]) & {"submit", "save", "send", "search", "confirm", "next", "continue", "ok", "apply", "add"}:
        score += 1.0
    if not e.get("inView", True):
        score -= 0.5
    return score


def select_content(snap: Snapshot, task: str | None, max_chars: int = 1200, max_lines: int = 20) -> tuple[list[str], int]:
    """Page text for the prompt: everything if it fits, otherwise the blocks that share most words
    with the task (document order kept). The task's own text (a page that repeats it) is dropped."""
    norm = lambda x: " ".join(_WORD.findall(x.lower()))
    # drop the task's own text (a page that repeats it) and text already shown as an element's name/context
    shown = " ".join(f'{e["name"]} {e.get("ctx", "")}' for e in snap.elements)
    blocks = [b for b in snap.content if (not task or norm(b) != norm(task)) and b not in shown]
    if sum(len(b) for b in blocks) <= max_chars and len(blocks) <= max_lines:
        return blocks, 0
    q = _tokens(task or "")
    ranked = sorted(range(len(blocks)), key=lambda i: (-len(_tokens(blocks[i]) & q), i))
    keep, used = set(), 0
    for i in ranked:
        if len(keep) >= max_lines or used + len(blocks[i]) > max_chars:
            continue
        keep.add(i)
        used += len(blocks[i])
    return [b for i, b in enumerate(blocks) if i in keep], len(blocks) - len(keep)


def render(snap: Snapshot, task: str | None = None, max_elements: int | None = 60,
           include_texts: bool = True) -> str:
    """Compact text rendering. With `task`, keep the top-`max_elements` most relevant."""
    els = snap.elements
    omitted = 0
    if task and max_elements and len(els) > max_elements:
        q = _tokens(task)
        scored = sorted(range(len(els)), key=lambda i: -relevance(els[i], q))
        keep = set(scored[:max_elements])
        omitted = len(els) - len(keep)
        els = [e for i, e in enumerate(els) if i in keep]  # keep document order
    lines = [f'PAGE "{snap.title}" {snap.url}']
    if include_texts and snap.texts:
        lines += snap.texts[:15]
    if include_texts and snap.content:
        blocks, skipped = select_content(snap, task)
        if blocks:
            lines.append("TEXT:")
            lines += [f"  {b}" for b in blocks]
            if skipped:
                lines.append(f"  ... {skipped} more text blocks omitted")
    lines += [_fmt_el(e) for e in els]
    if omitted:
        lines.append(f"... {omitted} less relevant elements omitted")
    return "\n".join(lines)


def render_json_full(snap: Snapshot) -> str:
    """Uncompressed baseline representation (what naive agents send)."""
    import json
    return json.dumps({"url": snap.url, "title": snap.title, "texts": snap.texts,
                       "content": snap.content, "elements": snap.elements}, ensure_ascii=False)


def diff(before: Snapshot, after: Snapshot) -> dict:
    """What changed, by semantic key — lets callers skip re-reading the whole page."""
    bk = {before.key(e): e for e in before.elements}
    ak = {after.key(e): e for e in after.elements}
    added = [e for k, e in ak.items() if k not in bk]
    removed = [e for k, e in bk.items() if k not in ak]
    changed = [e for k, e in ak.items() if k in bk and (bk[k].get("state") != e.get("state"))]
    new_texts = [t for t in after.texts if t not in before.texts]
    return {"url_changed": before.url != after.url, "added": added, "removed": removed,
            "changed": changed, "new_texts": new_texts}


def approx_tokens(s: str) -> int:
    return max(1, len(s) // 4)
