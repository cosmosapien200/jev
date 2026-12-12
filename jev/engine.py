"""JEV engine: the delegated-task loop and the direct semantic-batch path.

run_task(goal)   -> local model plans batches; executor runs them open-loop until the
                    page changes; deterministic expectation check; skill cache replay.
run_actions(...) -> big model supplies semantic actions; zero local inference unless a
                    target is ambiguous / missing, in which case the local model repairs
                    just that step.
"""
from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass, field

from .executor import RISKY, BatchResult, Executor, canonicalize, check_expect
from .observer import Snapshot, approx_tokens, diff, render
from .planner import plan
from .skills import SkillCache, template


@dataclass
class TaskReport:
    status: str = "fail"             # done | fail | needs_confirmation
    reason: str = ""
    ms: float = 0.0
    llm_calls: int = 0
    llm_ms: float = 0.0
    prompt_tokens: int = 0
    output_tokens: int = 0
    observations: int = 0
    observe_ms: float = 0.0
    actions: list[str] = field(default_factory=list)
    used_cache: bool = False
    replans: int = 0
    page_tokens_seen: int = 0        # tokens of page text shown to the model(s)
    final_url: str = ""
    pending: list = field(default_factory=list)   # actions held by the guard (blocked one first)
    trace: list = field(default_factory=list)     # per planner step: prompt, raw output, what ran

    def summary(self) -> dict:
        return {k: (round(v, 1) if isinstance(v, float) else v) for k, v in self.__dict__.items()
                if k not in ("pending", "trace")}


def _fmt_step(s) -> str:
    a = s.action
    tgt = a.get("id") or a.get("target") or (a.get("key") and str(tuple(a["key"])[:2])) or ""
    if s.key:  # name what was actually acted on, so the planner can tell its history apart
        tgt = f'{tgt} ({s.key[0]} "{s.key[1]}")' if a.get("id") else tgt
    v = f' "{a.get("value")}"' if a.get("value") else ""
    r = f" -> {s.resolved}" if s.resolved and s.resolved != a.get("id") else ""
    if s.op == "skipped":
        return f'{a["op"]} {tgt}{v}: {s.error}'
    return f'{a["op"]} {tgt}{v}{r}: {"ok" if s.ok else "FAILED " + s.error}'


COMMIT = re.compile(r"\b(save|submit|send|create|confirm|apply|add to cart|place order|book|pay|finish|done|update|register|sign up|search)\b", re.I)


VALUE_OPS = {"fill", "type", "select"}


def missing_values(task: str, done_steps: list[dict], plan_acts: list[dict], snap: Snapshot) -> list[str]:
    """Quoted task literals that no executed/planned action, target element or current
    field value accounts for. Deterministic, so it costs no inference.
    A value counts only where it is really entered: fill/type/select (after the same
    normalization the executor applies); clicks count by their element's name/context."""
    _, lits = template(task)
    if not lits:
        return []
    texts: list[str] = []
    for s in done_steps:
        if s["op"] in VALUE_OPS:
            texts.append(str(s.get("value", "")))
        if s.get("key"):
            texts += [s["key"][1] or "", s["key"][2] or ""]
    for a in plan_acts:
        el = snap.by_id.get(a.get("id", ""))
        if not el:
            continue
        op = canonicalize(a["op"], el, str(a.get("value", "")))
        if op in VALUE_OPS and (op != "select" or "options" in (el.get("state") or {})
                                or el["role"] in ("combobox", "listbox")):
            texts.append(str(a.get("value", "")))
        texts += [el["name"] or "", el.get("ctx") or ""]
    for e in snap.elements:  # values already present on the page (pre-filled / selected)
        v = (e.get("state") or {}).get("value")
        if v:
            texts.append(str(v))
    texts = [t.lower().strip() for t in texts if t]
    out = []
    for lit in lits:
        l = lit.lower().strip()
        ok = any(l == t for t in texts) if len(l) <= 3 else any(l in t for t in texts)
        if not ok:
            out.append(lit)
    return out


def row_target_mismatch(task: str, plan_acts: list[dict], snap: Snapshot) -> tuple[str, str] | None:
    """Reject an action aimed at a different table row than the quoted task entity."""
    _, literals = template(task)
    requested_rows = [value for value in literals if any(
        "row:" in (e.get("ctx") or "").lower() and value.casefold() in (e.get("ctx") or "").casefold()
        for e in snap.elements)]
    if not requested_rows:
        return None
    for action in plan_acts:
        if action.get("op") not in {"click", "select", "fill", "check", "uncheck"}:
            continue
        element = snap.by_id.get(action.get("id", ""))
        if not element or "row:" not in (element.get("ctx") or "").lower():
            continue
        context = (element.get("ctx") or "").casefold()
        if not any(value.casefold() in context for value in requested_rows):
            return requested_rows[0], f'{element["role"]} "{element["name"]}" in {element.get("ctx", "another row")}'
    return None


def dedupe_consecutive(steps: list[dict]) -> list[dict]:
    out = []
    for s in steps:
        if out and (out[-1]["op"], out[-1].get("key"), out[-1].get("value")) == (s["op"], s.get("key"), s.get("value")):
            continue
        out.append(s)
    return out


def drop_misplaced_fills(steps: list[dict]) -> list[dict]:
    """A value typed into one field and later typed into a different field was a mistake the first
    time (e.g. a message typed into the search box): drop that fill and an Enter pressed right after it."""
    out, skip_press_on = [], None
    for i, s in enumerate(steps):
        if skip_press_on is not None:
            if s["op"] == "press" and s.get("key") == skip_press_on:
                continue
            skip_press_on = None
        if s["op"] == "fill" and s.get("value") and any(
                t["op"] == "fill" and t.get("value") == s["value"] and t.get("key") != s.get("key")
                for t in steps[i + 1:]):
            skip_press_on = s.get("key")
            continue
        out.append(s)
    return out


def clean_trajectory(steps: list[dict]) -> list[dict]:
    """Keep only the final attempt of a run before caching it as a skill: drop everything
    before the last restart (last re-occurrence of the first step), consecutive repeats and
    values first typed into the wrong field."""
    steps = drop_misplaced_fills(steps)
    if not steps:
        return steps
    first = (steps[0]["op"], steps[0].get("key"), steps[0].get("value"))
    last = max(i for i, s in enumerate(steps) if (s["op"], s.get("key"), s.get("value")) == first)
    out = []
    for s in steps[last:]:
        if out and (out[-1]["op"], out[-1].get("key"), out[-1].get("value")) == (s["op"], s.get("key"), s.get("value")):
            continue
        out.append(s)
    return out


def _mark_optional(steps: list[dict]) -> list[dict]:
    """A remembered plain click inside a dialog (e.g. "Got it" on a one-time tip) may not be needed
    next time. Mark it optional so replay skips it when that dialog is absent. Never for the last
    step or for buttons that commit or destroy something: skipping those would change the outcome."""
    for i, s in enumerate(steps):
        k = s.get("key")
        if (s["op"] == "click" and k and re.search(r"(^|; )dialog:", k[2] or "") and i < len(steps) - 1
                and not COMMIT.search(k[1] or "") and not RISKY.search(k[1] or "")):
            s["optional"] = True
    return steps


SEARCH_NAME = re.compile(r"search|find|filter|look ?up", re.I)


def _looks_like_name(v: str) -> bool:
    words = v.split()
    return (0 < len(words) <= 5 and v[-1:] not in "?!.,"
            and all(w[0].isupper() or w[0].isdigit() for w in words if w[0].isalpha() or w[0].isdigit()))


def search_hint(task: str, snap: Snapshot, done_steps: list[dict]) -> str:
    """Deterministic hint: quoted task values that appear nowhere on the page, when the page has a
    search box. Small models otherwise pick a visible look-alike (another contact) instead of searching."""
    boxes = [e for e in snap.elements if e["role"] == "searchbox"
             or (e["role"] in ("textbox", "combobox") and SEARCH_NAME.search(e["name"] or ""))]
    if not boxes:
        return ""
    _, vals = template(task)
    used = {str(d.get("value", "")).lower() for d in done_steps}
    hay = " ".join([" ".join([e["name"] or "", e.get("ctx") or "", str((e.get("state") or {}).get("value", ""))])
                    for e in snap.elements] + list(snap.texts)).lower()
    # only values that look like a name/title ("Priya Nair", "Hotel Aurora") are things to find;
    # free text such as a message body is naturally absent and must not be searched for
    absent = [v for v in vals if v.lower() not in hay and v.lower() not in used and _looks_like_name(v)]
    if not absent:
        return ""
    b = boxes[0]
    return (f"NOTE: not on this page: {', '.join(chr(34) + v + chr(34) for v in absent)}. If one of them is "
            f"something to find (a person, item, record), do not pick a different one: type it into "
            f"[{b['id']}] {b['role']} \"{b['name']}\" first and wait for the results.\n")


def _on_page(lit: str, snap: Snapshot) -> bool:
    """Could this value be entered on the current page (an option or control named like it)?"""
    l = lit.lower().strip()
    for e in snap.elements:
        opts = [o.lower() for o in (e.get("state") or {}).get("options", [])]
        if l in opts or (len(l) > 3 and any(l in o for o in opts)):
            return True
        if len(l) > 3 and l in (e["name"] or "").lower() and e["role"] in ("option", "radio", "checkbox", "switch", "tab", "menuitem"):
            return True
    return False


def _unchanged(a: Snapshot, b: Snapshot) -> bool:
    if a.doc != b.doc or a.url != b.url:
        return False
    return ([(e["id"], e["name"], str(e.get("state"))) for e in a.elements] ==
            [(e["id"], e["name"], str(e.get("state"))) for e in b.elements] and a.texts == b.texts)


class Engine:
    def __init__(self, page, llm=None, *, skills: SkillCache | None = None,
                 guard: str = "allow", mode: str = "batch", compress: bool = True,
                 max_elements: int = 60, on_event=None):
        self.page = page
        self.llm = llm
        self.skills = skills
        self.on_event = on_event
        self.ex = Executor(page, guard=guard, on_event=on_event)
        self.mode = mode
        self.compress = compress
        self.max_elements = max_elements

    # ------------------------------------------------------------------ delegated task
    async def run_task(self, task: str, expect: dict | None = None, max_steps: int = 8,
                       use_cache: bool = True) -> TaskReport:
        rep = TaskReport()
        t0 = time.perf_counter()
        n_calls0 = len(self.llm.calls) if self.llm else 0
        self.ex.observations = 0
        start_url = self.page.url
        done_steps = []  # executed steps (with semantic keys) for the skill cache
        if self.on_event:
            self.on_event("task.start", {"task": task, "url": start_url, "expect": expect,
                                          "max_steps": max_steps})

        # 1. skill cache replay: zero inference. Try each remembered path in turn. A path that
        # fails before doing anything left the page untouched, so the next one can be tried. A
        # path that fails partway has changed the page: keep what it did (the model continues
        # from there, and the saved skill must include those steps).
        replayed: list[str] = []
        if use_cache and self.skills:
            raw_variants = self.skills.lookup_all(start_url, task)
            if self.on_event:
                self.on_event("skill_cache.lookup", {"url": start_url, "task": task,
                                                       "matches": len(raw_variants),
                                                       "enabled": self.skills.is_enabled(start_url, task)})
            variants = [_mark_optional(v) for v in raw_variants]
            for vi, cached in enumerate(variants):
                br = await self.ex.run(cached, stop_on_page_change=False)
                lines = [_fmt_step(s) for s in br.steps]
                rep.actions += [f"[cache {vi + 1}/{len(variants)}] " + l for l in lines]
                rep.trace.append({"step": 0, "kind": "cache replay", "variant": vi + 1,
                                  "executed": [f"[path {vi + 1}/{len(variants)}] " + l for l in lines]})
                ok, why = await check_expect(self.page, expect) if expect else (br.ok and not br.stopped_reason, "")
                if br.ok and not br.stopped_reason and ok:
                    rep.status, rep.reason, rep.used_cache = "done", f"replayed cached skill (path {vi + 1})", True
                    self.skills.promote(start_url, task, vi)
                    if self.on_event:
                        self.on_event("skill_cache.promote", {"task": task, "variant": vi + 1})
                        self.on_event("skill_cache.hit", {"task": task, "reason": rep.reason,
                                                           "actions": [s.action for s in br.steps]})
                    return self._finish(rep, t0, n_calls0)
                did = [s for s in br.steps if s.ok and s.op != "skipped"]
                rep.actions.append(f"[cache {vi + 1}/{len(variants)}] replay failed ({br.stopped_reason or why}) "
                                   f"after {len(did)} of {len(cached)} steps")
                if did:
                    done_steps = [{"op": s.op or s.action["op"], "value": s.action.get("value", ""), "key": s.key}
                                  for s in did]
                    replayed = [_fmt_step(s) for s in did]
                    break
            if variants:
                rep.actions.append("[cache] falling back to the planner")
                if self.on_event:
                    self.on_event("skill_cache.miss", {"task": task, "reason": "replay did not satisfy task"})
            elif self.on_event:
                reason = "workflow disabled by user" if not self.skills.is_enabled(start_url, task) else "no saved workflow matched"
                self.on_event("skill_cache.miss", {"task": task, "reason": reason})
        elif self.on_event:
            self.on_event("skill_cache.miss", {"task": task,
                                                "reason": "cache unavailable" if not self.skills else "cache bypassed for this run"})

        history: list[str] = (["(already done, by replaying a remembered path:)"] + replayed) if replayed else []
        note = ""
        audits = 0
        snap = await self.ex.observe()
        for step in range(max_steps):
            mark = len(rep.actions)
            try:
                try:
                    out, call, page_txt = await plan(self.llm, task, snap, history, mode=self.mode,
                                                     compress=self.compress, max_elements=self.max_elements,
                                                     note=note + search_hint(task, snap, done_steps))
                except Exception as ex:  # model server error, e.g. prompt larger than the context window
                    up = getattr(ex, "user_prompt", "")
                    rep.trace.append({"step": step + 1, "kind": "plan", "user_prompt": up,
                                      "raw_output": f"(no output: {str(ex)[:300]})", "llm_ms": 0,
                                      "prompt_tokens": approx_tokens(up), "cached_prompt_tokens": 0, "output_tokens": 0})
                    rep.status, rep.reason = "fail", f"model call failed: {str(ex)[:200]}"
                    break
                rep.page_tokens_seen += approx_tokens(page_txt)
                rep.trace.append({"step": step + 1, "kind": "plan", "user_prompt": call.user, "raw_output": call.raw,
                                  "llm_ms": round(call.ms), "prompt_tokens": call.prompt_tokens,
                                  "cached_prompt_tokens": call.cached_tokens, "output_tokens": call.output_tokens})
                note = ""
                acts = [a for a in out["actions"] if a.get("op")]
                for a in acts:
                    if not a.get("id"):
                        a.pop("id", None)
                mismatch = row_target_mismatch(task, acts, snap)
                if mismatch:
                    wanted, actual = mismatch
                    if audits >= 2:
                        rep.status, rep.reason = "fail", f'row target did not match requested entity "{wanted}": {actual}'
                        break
                    audits += 1
                    rep.replans += 1
                    rep.actions.append(f'[audit] held action for wrong row; task names "{wanted}", plan chose {actual}')
                    note = (f'REJECTED: the requested row is "{wanted}", but your action selected {actual}. '
                            "Do not act on that row. Use the row whose context exactly matches the requested person/item.\n")
                    continue
                if out["status"] == "fail" and not acts:
                    rep.status, rep.reason = "fail", "planner gave up"
                    break
                # Plan audit (deterministic): a forgotten task value must be caught BEFORE the
                # commit click (save/submit/send/...), which is often irreversible.
                commit_i = next((i for i, a in enumerate(acts) if a["op"] == "click"
                                 and COMMIT.search((snap.by_id.get(a.get("id", "")) or {}).get("name") or "")), None)
                missing = missing_values(task, done_steps, acts, snap) if (
                    audits < 2 and (out["status"] == "done" or commit_i is not None)) else []
                if missing and commit_i is not None:
                    # run the safe prefix, then decide whether committing now would lose a value
                    after, pre_failed = snap, False
                    if commit_i > 0:
                        pre = await self.ex.run(acts[:commit_i], snap)
                        pre_failed = bool(pre.stopped_reason)
                        for st in pre.steps:
                            history.append(_fmt_step(st))
                            rep.actions.append(_fmt_step(st))
                            if st.ok:
                                done_steps.append({"op": st.op or st.action["op"], "value": st.action.get("value", ""), "key": st.key})
                        after = await self.ex.observe()
                    revealed = {after.key(e) for e in after.elements} - {snap.key(e) for e in snap.elements}
                    enterable = [m for m in missing if _on_page(m, after)]
                    if missing and not enterable:
                        # an untouched text field could still take a missing value
                        used = {tuple(d["key"]) for d in done_steps if d.get("key") and d["op"] in VALUE_OPS}
                        free = [e for e in after.elements if e["role"] in ("textbox", "searchbox", "spinbutton")
                                and after.key(e) not in used and not (e.get("state") or {}).get("disabled")]
                        if free:
                            enterable = missing
                    if pre_failed or revealed or enterable:
                        audits += 1
                        rep.replans += 1
                        rep.actions.append(f"[audit] values {missing} not entered yet; commit held back, re-planning")
                        note = ("NOTE: these task values have not been entered/chosen yet: " + ", ".join(f'"{m}"' for m in missing)
                                + ". Do that before saving/submitting.\n")
                        snap = after
                        continue
                    acts, snap = acts[commit_i:], after  # values belong to a later page: commit
                elif missing and out["status"] == "done" and commit_i is None:
                    audits += 1
                    rep.actions.append(f"[audit] plan claims done but values {missing} unused; will re-plan after it")
                    out["status"] = "continue"
                    note = ("NOTE: these task values have not been entered/chosen yet: " + ", ".join(f'"{m}"' for m in missing) + ".\n")
                br: BatchResult = await self.ex.run(acts, snap)
                for s in br.steps:
                    history.append(_fmt_step(s))
                    rep.actions.append(_fmt_step(s))
                    if s.ok:
                        done_steps.append({"op": s.op or s.action["op"], "value": s.action.get("value", ""), "key": s.key})
                if br.stopped_reason == "needs_confirmation":
                    rep.status, rep.reason = "needs_confirmation", br.steps[-1].error
                    # Keep the blocked action and its remaining batch. Confirmation must resume
                    # here, without replaying actions that already ran earlier in this task.
                    rep.pending = br.remaining
                    break
                if br.remaining:
                    history.append(f"(page changed; {len(br.remaining)} planned actions skipped — re-plan from the new page)")
                    rep.replans += 1
                claims_done = out["status"] == "done" and not br.remaining and not br.stopped_reason
                # one fresh observation per loop: used for both verification and next plan
                prev = snap
                snap = await self.ex.observe()
                if not claims_done and br.steps and br.steps[-1].ok:
                    # UI may render asynchronously (fetch/timer after the click): give it up to
                    # ~1.5s to change before spending an inference on an unchanged page
                    deadline = time.perf_counter() + 1.5
                    while _unchanged(prev, snap) and time.perf_counter() < deadline:
                        await asyncio.sleep(0.1)
                        snap = await self.ex.observe()
                    if _unchanged(prev, snap):
                        history.append("(those actions had NO visible effect on the page; do not repeat them, try something else)")
                if claims_done or (expect and not br.stopped_reason):
                    exp = expect or ({"text": out.get("success_text")} if out.get("success_text") else None)
                    ok, why = await check_expect(self.page, exp)
                    if ok and (claims_done or expect):
                        rep.status, rep.reason = "done", why
                        break
                    if claims_done:
                        note = f"NOTE: you said done but verification failed: {why}. Check the page and continue.\n"
                if br.stopped_reason == "error":
                    note += "NOTE: last action failed; choose a different element or approach.\n"
            finally:
                if rep.trace and rep.trace[-1].get("step") == step + 1:
                    rep.trace[-1]["executed"] = rep.actions[mark:]
        else:
            rep.reason = "step budget exhausted"

        if rep.status == "done" and self.skills and done_steps and not rep.used_cache:
            empty = Snapshot("", "", [], [], {})
            # prefer the trimmed final attempt; if trimming lost a task value, keep the whole run.
            # Never cache a run that left task values unused: it may be "done" but wrong.
            for steps in (clean_trajectory(done_steps), dedupe_consecutive(done_steps)):
                if not missing_values(task, steps, [], empty):
                    self.skills.store(start_url, task, steps)
                    if self.on_event:
                        self.on_event("skill_cache.store", {"task": task, "steps": steps,
                                                             "step_count": len(steps)})
                    break
        return self._finish(rep, t0, n_calls0)

    # ------------------------------------------------------------- big-model semantic batch
    async def run_actions(self, actions: list[dict], expect: dict | None = None,
                          repair: bool = True) -> TaskReport:
        """Execute semantic actions written by a big model. Ambiguous/missing targets are
        repaired by the local model (one small call) instead of bouncing to the big model."""
        rep = TaskReport()
        t0 = time.perf_counter()
        if self.on_event:
            self.on_event("actions.start", {"actions": actions, "expect": expect})
        n_calls0 = len(self.llm.calls) if self.llm else 0
        self.ex.observations = 0
        before = await self.ex.observe()
        snap = before
        queue = list(actions)
        repairs = 0
        while queue:
            br = await self.ex.run(queue, snap, stop_on_page_change=False)
            rep.actions += [_fmt_step(s) for s in br.steps]
            if br.stopped_reason == "needs_confirmation":
                rep.status, rep.reason, rep.pending = "needs_confirmation", br.steps[-1].error, br.remaining
                return self._finish(rep, t0, n_calls0)
            if br.stopped_reason != "error":
                break
            failed = br.steps[-1]
            if not (repair and self.llm) or repairs >= 3:
                rep.reason = failed.error
                return self._finish(rep, t0, n_calls0)
            repairs += 1
            snap = await self.ex.observe()
            fixed = await self._repair(failed.action, failed.error, snap, rep)
            if not fixed:
                rep.reason = f"could not repair: {failed.error}"
                return self._finish(rep, t0, n_calls0)
            queue = [fixed] + br.remaining
            rep.replans += 1
        ok, why = await check_expect(self.page, expect)
        rep.status, rep.reason = ("done" if ok else "fail"), why
        after = await self.ex.observe()
        d = diff(before, after)
        rep.reason += f" | diff: url_changed={d['url_changed']} +{len(d['added'])} -{len(d['removed'])} ~{len(d['changed'])}"
        return self._finish(rep, t0, n_calls0)

    async def _repair(self, action: dict, error: str, snap: Snapshot, rep: TaskReport) -> dict | None:
        intent = f'{action["op"]} {action.get("target") or action.get("id")}' + (f' value "{action["value"]}"' if action.get("value") else "")
        task = f"Perform exactly this one step: {intent}. (Previous attempt failed: {error})"
        out, call, page_txt = await plan(self.llm, task, snap, [], mode="step", max_elements=self.max_elements)
        rep.page_tokens_seen += approx_tokens(page_txt)
        if not out["actions"] or not out["actions"][0].get("id"):
            return None
        a = out["actions"][0]
        return {"op": action["op"], "id": a["id"], "value": action.get("value", a.get("value", ""))}

    def _finish(self, rep: TaskReport, t0: float, n_calls0: int) -> TaskReport:
        rep.ms = (time.perf_counter() - t0) * 1000
        if self.llm:
            calls = self.llm.calls[n_calls0:]
            rep.llm_calls = len(calls)
            rep.llm_ms = sum(c.ms for c in calls)
            rep.prompt_tokens = sum(c.prompt_tokens for c in calls)
            rep.output_tokens = sum(c.output_tokens for c in calls)
        rep.observations = self.ex.observations
        rep.final_url = self.page.url
        if self.on_event:
            self.on_event("task.finish", {"status": rep.status, "reason": rep.reason,
                                           "used_cache": rep.used_cache, "llm_calls": rep.llm_calls,
                                           "input_tokens": rep.prompt_tokens, "output_tokens": rep.output_tokens,
                                           "actions": rep.actions, "final_url": rep.final_url})
        return rep

    async def snapshot_text(self, focus: str | None = None, max_elements: int = 80) -> str:
        snap = await self.ex.observe()
        return render(snap, focus, max_elements)
