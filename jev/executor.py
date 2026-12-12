"""Browser Execution Engine: validates and runs JEV actions through Playwright.

Key behaviours
* Actions target either an element id from a snapshot ("id": "e12") or a semantic
  target ("target": 'button "Send" near "Bob"'), resolved deterministically.
* Event-driven settling (MutationObserver quiet window) instead of fixed sleeps.
* Self-healing: if an id went stale (node re-rendered) it is re-resolved by its
  semantic key; if a semantic target is not on the page yet it is polled for.
* Batch stops early when the page changed under it (URL change / target gone),
  returning the remaining actions so the caller can re-plan from a fresh snapshot.
* Irreversible-action guard: send/delete/pay/... can be blocked pending confirmation.
"""
from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass, field

from .observer import Snapshot, observe
from .resolver import Target, resolve, resolve_key

OPS = ["click", "fill", "type", "press", "select", "check", "uncheck", "hover",
       "scroll", "navigate", "wait", "wait_for"]
NEEDS_TARGET = {"click", "fill", "type", "select", "check", "uncheck", "hover"}
RISKY = re.compile(r"\b(delete|remove|pay|purchase|buy|place order|checkout|transfer|send|submit order|confirm payment|unsubscribe|deactivate|destroy)\b", re.I)

SETTLE_JS = """(q) => new Promise(res => {
  let t; const done = () => { obs.disconnect(); res(true); };
  const obs = new MutationObserver(() => { clearTimeout(t); t = setTimeout(done, q.quiet); });
  obs.observe(document, {subtree: true, childList: true, attributes: true, characterData: true});
  t = setTimeout(done, q.quiet); setTimeout(done, q.max);
})"""


BUSY_JS = """() => {
  if (document.readyState === 'loading') return true;
  const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== 'hidden'; };
  for (const el of document.querySelectorAll('[aria-busy=true],[role=progressbar]')) if (vis(el)) return true;
  const w = document.createTreeWalker(document.body || document.documentElement, NodeFilter.SHOW_TEXT);
  let n, k = 0;
  while ((n = w.nextNode()) && k++ < 5000) {
    const t = n.nodeValue.trim();
    if (t.length && t.length < 30 && /^(loading|please wait|searching)\\b|^loading…$/i.test(t) && n.parentElement && vis(n.parentElement)) return true;
  }
  return false;
}"""

CHECK_WORDS = {"checked", "check", "true", "on", "yes", "enable", "enabled", "select", "selected"}
UNCHECK_WORDS = {"unchecked", "uncheck", "false", "off", "no", "disable", "disabled", "unselect", "deselect"}
TEXT_ROLES = {"textbox", "searchbox", "spinbutton"}
TOGGLE_ROLES = {"checkbox", "switch", "radio", "menuitemcheckbox"}


KEY_NAMES = {"enter", "tab", "escape", "esc", "backspace", "delete", "space", "home", "end", "pageup",
             "pagedown", "arrowup", "arrowdown", "arrowleft", "arrowright", "insert"} | {f"f{i}" for i in range(1, 13)}


def is_key(v: str) -> bool:
    v = v.strip().lower()
    return not v or v in KEY_NAMES or ("+" in v and len(v) > 1)


def canonicalize(op: str, el: dict, value: str) -> str:
    """Map sloppy-but-unambiguous model output onto the op it obviously means."""
    v = (value or "").strip()
    role, name = el["role"], (el["name"] or "")
    st = el.get("state") or {}
    is_dropdown = role in ("combobox", "listbox")
    if op == "press" and role in TEXT_ROLES and not is_key(v):
        return "fill"  # press "2" into a field means "enter 2" (pressing would append to "1")
    if op == "click" and v and v.lower() != name.lower():
        if role in TOGGLE_ROLES and v.lower() in CHECK_WORDS:
            return "check"
        if role in TOGGLE_ROLES and v.lower() in UNCHECK_WORDS and role != "radio":
            return "uncheck"
        if role in TEXT_ROLES:
            return "fill"
        if is_dropdown:
            return "select"
    if op in ("fill", "type") and is_dropdown and st.get("options") is not None:
        return "select"  # native <select>
    if op == "fill" and role == "combobox" and not st.get("type") and "value" not in st:
        return "select"  # button-like custom combobox: cannot be typed into
    if op == "select" and role in TOGGLE_ROLES:
        return "check"   # "select" a radio / checkbox
    if op in ("check", "uncheck") and role not in TOGGLE_ROLES:
        return "select" if (is_dropdown and v) else "click"
    return op


def value_names_other_toggle(snap: Snapshot, el: dict, op: str, value: str) -> dict | None:
    """`check radio "Enterprise"` with value "Pro": if the value exactly names a different
    toggle/tab/option of the same kind, return that element."""
    v = (value or "").strip().lower()
    kinds = TOGGLE_ROLES | {"tab", "option"}
    if op not in ("click", "check") or el["role"] not in kinds or not v or v == (el["name"] or "").lower():
        return None
    if v in CHECK_WORDS or v in UNCHECK_WORDS:
        return None
    m = [e for e in snap.elements if e["role"] == el["role"] and e["id"] != el["id"] and (e["name"] or "").lower() == v]
    return m[0] if len(m) == 1 else None


class Blocked(Exception):
    pass


@dataclass
class StepResult:
    action: dict
    ok: bool
    ms: float
    error: str = ""
    resolved: str | None = None
    key: tuple | None = None
    risky: bool = False
    op: str = ""          # the op actually executed (after canonicalization)


@dataclass
class BatchResult:
    steps: list[StepResult] = field(default_factory=list)
    stopped_reason: str = ""          # "", "error", "page_changed", "needs_confirmation"
    remaining: list[dict] = field(default_factory=list)
    snapshot: Snapshot | None = None   # last snapshot the executor used

    @property
    def ok(self):
        return not self.stopped_reason or self.stopped_reason == "page_changed"


class Executor:
    def __init__(self, page, *, action_timeout_ms: int = 3000, settle_quiet_ms: int = 60,
                 settle_max_ms: int = 1500, find_timeout_ms: int = 1500, guard: str = "allow",
                 on_event=None):
        self.page = page
        self.find_timeout = find_timeout_ms
        self.timeout = action_timeout_ms
        self.quiet = settle_quiet_ms
        self.settle_max = settle_max_ms
        self.guard = guard  # "allow" | "block"
        self.on_event = on_event
        self.observations = 0
        self._nav_pending = False
        page.on("request", self._on_request)
        page.on("domcontentloaded", self._on_dcl)

    def _on_request(self, req):
        try:
            if req.is_navigation_request() and req.frame == self.page.main_frame:
                self._nav_pending = True
        except Exception:
            pass

    def _on_dcl(self, *_):
        self._nav_pending = False

    async def observe(self) -> Snapshot:
        self.observations += 1
        snap = await observe(self.page)
        if self.on_event:
            self.on_event("browser.observe", {
                "url": snap.url, "title": snap.title, "element_count": len(snap.elements),
                "elements": snap.elements, "texts": snap.texts, "document_token": snap.doc,
            })
        return snap

    async def settle(self, busy_max_ms: int = 4000):
        """Wait until the page is usable: a navigation the action started has loaded,
        DOM mutations went quiet, and no loading indicator is visible."""
        await asyncio.sleep(0.03)  # let a click/submit-triggered navigation start
        deadline = time.perf_counter() + 10
        while self._nav_pending and time.perf_counter() < deadline:
            await asyncio.sleep(0.02)
        for _ in range(3):
            try:
                await self.page.wait_for_load_state("domcontentloaded", timeout=5000)
                await self.page.evaluate(SETTLE_JS, {"quiet": self.quiet, "max": self.settle_max})
                end = time.perf_counter() + busy_max_ms / 1000
                while await self.page.evaluate(BUSY_JS) and time.perf_counter() < end:
                    await asyncio.sleep(0.05)
                return
            except Exception:
                # context destroyed by a navigation: wait for the new document, retry
                await asyncio.sleep(0.05)

    def _locator(self, snap: Snapshot, eid: str):
        el = snap.by_id.get(eid)
        if el and el.get("frame"):
            fr = self.page.frames[el["frame"]]
            raw = eid[len(f"f{el['frame']}"):]
            return fr.locator(f'[data-jev-id="{raw}"]')
        return self.page.locator(f'[data-jev-id="{eid}"]')

    async def current_doc(self) -> str | None:
        try:
            return await self.page.evaluate("() => window.__jevDoc || null")
        except Exception:
            return None

    async def _find(self, snap: Snapshot, a: dict, dirty: bool = False) -> tuple[str | None, Snapshot, str]:
        """Return (element id, snapshot it came from, error).
        `dirty`: an action ran since `snap` was taken, so semantic targets must be
        resolved against a fresh observation (ids stay valid, names may not)."""
        if dirty and (a.get("target") or a.get("key")):
            snap = await self.observe()
        if a.get("id"):
            eid = a["id"]
            same_doc = snap.doc and await self.current_doc() == snap.doc
            if same_doc and eid in snap.by_id and await self._locator(snap, eid).count() == 1:
                return eid, snap, ""
            # stale node or new document: re-observe and re-resolve by semantic key
            key = snap.key(snap.by_id[eid]) if eid in snap.by_id else None
            old_doc = snap.doc
            snap = await self.observe()
            if snap.doc == old_doc and eid in snap.by_id:
                return eid, snap, ""
            if snap.doc != old_doc:
                return None, snap, f"page changed: {eid} belonged to the previous page"
            if key:
                nid = resolve_key(snap, key)
                if nid:
                    return nid, snap, ""
            return None, snap, f"element {eid} no longer present"
        if a.get("key"):  # cached-skill replay: exact semantic key, poll until present
            deadline = time.perf_counter() + self.find_timeout / 1000
            if snap.url != self.page.url:
                snap = await self.observe()
            while True:
                nid = resolve_key(snap, tuple(a["key"]))
                if nid:
                    return nid, snap, ""
                if time.perf_counter() > deadline:
                    return None, snap, f"cached element {tuple(a['key'])} not found"
                await asyncio.sleep(0.1)
                snap = await self.observe()
        if a.get("target"):
            t = Target.parse(a["target"])
            deadline = time.perf_counter() + self.find_timeout / 1000
            first = True
            while True:
                if not first:
                    snap = await self.observe()
                first = False
                r = resolve(snap, t)
                if r.id and await self._locator(snap, r.id).count() == 1:
                    return r.id, snap, ""
                if r.candidates and "ambiguous" in r.reason:
                    cands = "; ".join(f'[{e["id"]}] {e["role"]} "{e["name"]}" <{e.get("ctx","")}>' for _, e in r.candidates)
                    return None, snap, f"{r.reason} -> {cands}"
                if time.perf_counter() > deadline:
                    return None, snap, r.reason
                await asyncio.sleep(0.1)
        return None, snap, "action has no id/target"

    async def run(self, actions: list[dict], snap: Snapshot | None = None,
                  stop_on_page_change: bool = True) -> BatchResult:
        res = BatchResult()
        if self.on_event:
            self.on_event("browser.action_batch", {"input": actions, "action_count": len(actions)})

        def record_step(step: StepResult):
            res.steps.append(step)
            if self.on_event:
                self.on_event("browser.action", {
                    "input": step.action,
                    "output": {"ok": step.ok, "error": step.error, "resolved": step.resolved,
                               "key": step.key, "risky": step.risky, "executed_op": step.op},
                    "duration_ms": round(step.ms, 1),
                })

        if snap is None:
            snap = await self.observe()
        dirty = False
        for i, a in enumerate(actions):
            t0 = time.perf_counter()
            op = a.get("op")
            if op not in OPS:
                record_step(StepResult(a, False, 0, f"unknown op {op}"))
                res.stopped_reason, res.remaining = "error", actions[i + 1:]
                break
            eid, key, risky = None, None, False
            try:
                if op in NEEDS_TARGET or (op in ("press", "scroll") and (a.get("id") or a.get("target") or a.get("key"))):
                    if stop_on_page_change and a.get("id") and dirty and await self.current_doc() != snap.doc:
                        # a new document loaded: ids planned on the old page are meaningless
                        res.stopped_reason, res.remaining = "page_changed", actions[i:]
                        break
                    eid, snap, err = await self._find(snap, a, dirty)
                    if not eid and a.get("optional"):
                        # a remembered popup step whose popup did not appear this time
                        record_step(StepResult(a, True, (time.perf_counter() - t0) * 1000,
                                               "skipped: not on the page (optional popup step)", op="skipped"))
                        continue
                    if not eid:
                        record_step(StepResult(a, False, (time.perf_counter() - t0) * 1000, err))
                        res.stopped_reason = "page_changed" if (a.get("id") and stop_on_page_change) else "error"
                        res.remaining = actions[i:] if res.stopped_reason == "page_changed" else actions[i + 1:]
                        break
                    el = snap.by_id[eid]
                    alt = value_names_other_toggle(snap, el, op, str(a.get("value", "")))
                    if alt:  # id and value disagree; the explicit name is the stronger signal
                        eid, el = alt["id"], alt
                    key = snap.key(el)
                    risky = op == "click" and bool(RISKY.search(el["name"] or ""))
                    if risky and self.guard == "block" and not a.get("confirmed"):
                        record_step(StepResult(a, False, 0, f'blocked irreversible action: click {el["role"]} "{el["name"]}"', eid, key, True))
                        res.stopped_reason, res.remaining = "needs_confirmation", actions[i:]
                        break
                    op = canonicalize(op, el, str(a.get("value", "")))
                    if op == "select" and "options" not in (el.get("state") or {}) and el["role"] not in (
                            "combobox", "listbox", "button", "textbox", "searchbox"):
                        raise RuntimeError(f'cannot select "{a.get("value")}" in {el["role"]} "{el["name"]}": not a dropdown')
                    await self._do(op, self._locator(snap, eid), a, el)
                else:
                    await self._do(op, None, a)
                await self.settle()
                dirty = True
                record_step(StepResult(a, True, (time.perf_counter() - t0) * 1000, "", eid, key, risky, op))
            except Exception as ex:  # noqa: BLE001
                msg = str(ex).split("\n")[0][:200]
                record_step(StepResult(a, False, (time.perf_counter() - t0) * 1000, msg, eid, key, risky))
                res.stopped_reason, res.remaining = "error", actions[i + 1:]
                break
        res.snapshot = snap
        if self.on_event:
            self.on_event("browser.action_batch.result", {
                "action_count": len(actions), "completed_count": len(res.steps),
                "stopped_reason": res.stopped_reason, "remaining": res.remaining,
            })
        return res

    async def _do(self, op: str, loc, a: dict, el: dict | None = None):
        v = a.get("value", "")
        to = self.timeout
        if op == "select" and el is not None and "options" not in (el.get("state") or {}):
            await self._custom_select(loc, el, str(v))
            return
        if op == "click":
            await loc.click(timeout=to)
        elif op == "fill":
            await loc.fill(str(v), timeout=to)
        elif op == "type":
            await loc.press_sequentially(str(v), timeout=to)
        elif op == "press":
            if loc is not None:
                await loc.press(v or "Enter", timeout=to)
            else:
                await self.page.keyboard.press(v or "Enter")
        elif op == "select":
            # pick the option from the snapshot first (exact, then unique partial match), so a
            # near-miss label ("Tokyo" for "Tokyo Haneda (HND)") costs no Playwright timeout
            opts = (el.get("state") or {}).get("options", []) if el else []
            want = str(v).strip().lower()
            exact = [o for o in opts if o.strip().lower() == want]
            part = [o for o in opts if want and want in o.lower()]
            label = exact[0] if exact else (part[0] if len(part) == 1 else None)
            if label is not None:
                await loc.select_option(label=label, timeout=to)
            else:
                await loc.select_option(str(v), timeout=to)  # by option value attribute
        elif op == "check":
            await loc.set_checked(True, timeout=to, force=False)
        elif op == "uncheck":
            await loc.set_checked(False, timeout=to)
        elif op == "hover":
            await loc.hover(timeout=to)
        elif op == "scroll":
            dy = -600 if str(v).lower() == "up" else 600
            if loc is not None:
                await loc.scroll_into_view_if_needed(timeout=to)
            else:
                await self.page.mouse.wheel(0, dy)
        elif op == "navigate":
            await self.page.goto(str(v), wait_until="domcontentloaded")
        elif op == "wait":
            await asyncio.sleep(min(float(v or 500), 5000) / 1000)
        elif op == "wait_for":
            await self.page.get_by_text(str(v)).first.wait_for(timeout=to)

    async def _custom_select(self, loc, el: dict, value: str):
        """Custom (ARIA) combobox / dropdown: open it, wait for options, click the match.
        For editable comboboxes (autocomplete inputs) type the value first."""
        editable = el["role"] in ("combobox", "textbox", "searchbox") and await loc.evaluate(
            "e => e.tagName === 'INPUT' || e.tagName === 'TEXTAREA' || e.isContentEditable")
        if editable:
            await loc.fill(value, timeout=self.timeout)
        else:
            await loc.click(timeout=self.timeout)
        await self.settle()
        t = Target("option", value)
        deadline = time.perf_counter() + self.timeout / 1000
        while True:
            snap = await self.observe()
            opts = [e for e in snap.elements if e["role"] in ("option", "menuitem", "menuitemradio", "treeitem")]
            if opts:
                sub = Snapshot(snap.url, snap.title, opts, [], {}, snap.doc)
                r = resolve(sub, t, min_score=4.0)
                if r.id:
                    await self._locator(snap, r.id).click(timeout=self.timeout)
                    return
            if time.perf_counter() > deadline:
                if editable:
                    await loc.press("Enter")
                    return
                raise RuntimeError(f'no option matching "{value}" appeared' + (
                    f' (options: {", ".join(o["name"] for o in opts[:8])})' if opts else ""))
            await asyncio.sleep(0.1)


async def check_expect(page, expect: dict | None) -> tuple[bool, str]:
    """Deterministic postcondition check — replaces a 'did it work?' LLM call."""
    if not expect:
        return True, "no expectation"
    try:
        body = await page.evaluate("() => document.body.innerText")
    except Exception:
        await page.wait_for_load_state("domcontentloaded")
        body = await page.evaluate("() => document.body.innerText")
    low = body.lower()
    if (t := expect.get("text")) and t.lower() not in low:
        return False, f'text "{t}" not on page'
    if (t := expect.get("not_text")) and t.lower() in low:
        return False, f'text "{t}" still on page'
    if (u := expect.get("url")) and u not in page.url:
        return False, f'url does not contain "{u}" ({page.url})'
    return True, "expectation met"
