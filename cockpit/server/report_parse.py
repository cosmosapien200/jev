"""Turn the text JEV's MCP tools return into structured receipt lines."""
from __future__ import annotations

import re

_STATUS = re.compile(r"^STATUS:\s*(\w+)(?:\s*\((.*)\))?", re.M)
_CACHE = re.compile(r"^\[cache (\d+)/(\d+)\]\s*(.*)$")
_PATH = re.compile(r"^\[path (\d+)/(\d+)\]\s*")
_KEY = re.compile(r"^\('([^']*)', '((?:[^'\\]|\\.)*)'\)")
_IDN = re.compile(r'^(f?\d*e\d+) \((\w+) "(.*?)"\)')


def parse_step(line: str) -> dict:
    """'click e12 (button "Send message") "hi": ok' -> {op, role, name, value, ok, error, source}"""
    src = "copilot"
    m = _CACHE.match(line)
    path = None
    if m:
        src, path, line = "autopilot", int(m.group(1)), m.group(3)
    if line.startswith("[audit]"):
        return {"kind": "audit", "text": line[7:].strip(), "source": "audit"}
    if "replay failed" in line or "replay crashed" in line:
        return {"kind": "replay_failed", "text": line, "source": "autopilot", "path": path}
    if line.startswith("[cache]"):
        return {"kind": "note", "text": line.replace("[cache]", "").strip(), "source": "autopilot"}
    if line.startswith("("):
        return {"kind": "note", "text": line, "source": src}
    op, _, rest = line.partition(" ")
    status = "ok"
    err = ""
    m2 = re.search(r":\s*(ok|FAILED .*|skipped.*|not on the page.*)$", rest)
    if m2:
        st = m2.group(1)
        rest = rest[:m2.start()]
        if st.startswith("FAILED"):
            status, err = "failed", st[7:]
        elif st != "ok":
            status, err = "skipped", st
    rest = re.sub(r" -> \S+$", "", rest.strip())
    role = name = value = ""
    mk = _KEY.match(rest)
    mi = _IDN.match(rest)
    if mk:
        role, name = mk.group(1), mk.group(2)
        rest = rest[mk.end():]
    elif mi:
        role, name = mi.group(2), mi.group(3)
        rest = rest[mi.end():]
    else:
        mt = re.match(r'^(\w+) "(.*?)"', rest)
        if mt:
            role, name = mt.group(1), mt.group(2)
            rest = rest[mt.end():]
        else:
            tok, _, rest = rest.partition(" ")
            name = tok
    mv = re.search(r'"(.*)"\s*$', rest.strip())
    if mv:
        value = mv.group(1)
    return {"kind": "step", "op": op, "role": role, "name": name, "value": value, "ok": status == "ok",
            "status": status, "error": err, "source": src, "path": path}


def parse_task_report(text: str) -> dict:
    m = _STATUS.search(text)
    status = (m.group(1) if m else "unknown").lower()
    head = m.group(2) if m else ""
    calls = re.search(r"local model calls: (\d+)", head or "")
    reason = re.search(r"^REASON:\s*(.*)$", text, re.M)
    acts = []
    block = re.search(r"^ACTIONS \(in order, as executed\):\n((?:  .*\n?)+)", text, re.M)
    if block:
        for ln in block.group(1).splitlines():
            ln = ln.strip()
            if ln and not ln.startswith("..."):
                acts.append(parse_step(ln))
    used_cache = "replayed a cached skill" in (head or "")
    replay_failed = any(a["kind"] == "replay_failed" for a in acts)
    route = "autopilot" if used_cache else ("autopilot→copilot" if replay_failed else "copilot")
    if not acts and status != "done":
        route = "none"
    return {"status": status, "head": head, "reason": reason.group(1) if reason else "",
            "local_calls": int(calls.group(1)) if calls else None, "used_cache": used_cache,
            "route": route, "steps": acts}


def parse_act_report(text: str) -> dict:
    m = _STATUS.search(text)
    status = (m.group(1) if m else "unknown").lower()
    steps = []
    block = re.search(r"^STEPS:\n((?:  .*\n?)+)", text, re.M)
    if block:
        for ln in block.group(1).splitlines():
            mm = re.match(r"\s*(\d+)\.\s+(ok|FAILED|-|not run)\s+(.*)$", ln)
            if mm:
                steps.append({"kind": "step", "text": mm.group(3), "ok": mm.group(2) == "ok", "source": "direct",
                              "repaired": "repaired by local model" in ln})
    return {"status": status, "steps": steps, "head": m.group(2) if m else ""}
