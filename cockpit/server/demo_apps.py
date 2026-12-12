"""Agent A's demo apps (jev/sites/demo: Mailpost, Basketly, Huddle, ...) as cockpit missions.

Read-only: the task list, set-up steps and ground-truth checkers come from `bench/demo_tasks.py` in JEV_ROOT and
are re-imported on every use, so edits there show up without restarting the cockpit. If that file is mid-edit and
does not import, the demo apps simply disappear from the mission list until it does.
"""
from __future__ import annotations

import importlib
import re
import sys

APPS = {  # suite key -> how the cockpit shows it
    "mail": {"name": "Mailpost", "icon": "✉️", "blurb": "A webmail client: folders, labels, bulk actions, compose and reply."},
    "shop": {"name": "Basketly", "icon": "🧺", "blurb": "A store with cart, coupons, addresses and checkout (test card only)."},
    "chat": {"name": "Huddle", "icon": "💬", "blurb": "A team chat: channels, threads, reactions, private channels."},
    "travel": {"name": "StayFinder", "icon": "🏨", "blurb": "Hotel search with filters, dates and bookings."},
}
# instructions that end in an irreversible step: the guard is on by default for these
RISKY = re.compile(r"\b(pay|place the order|checkout|check out|delete|cancel|send|book)\b", re.I)


def _module():
    name = "bench.demo_tasks"
    if name in sys.modules:
        return importlib.reload(sys.modules[name])
    return importlib.import_module(name)


def _title(t: dict) -> str:
    """The instruction itself, shortened: more telling than the task id ("Add bottle")."""
    s = re.sub(r"\s+", " ", t["task"]).strip()
    return s if len(s) <= 64 else s[:61].rsplit(" ", 1)[0] + "…"


def load() -> tuple[list[dict], dict[str, dict]]:
    """-> (apps in missions.json shape, {mission id: task dict}); ([], {}) when demo_tasks is unavailable."""
    try:
        mod = _module()
        suites = mod.SUITES
    except Exception:  # noqa: BLE001  (missing, or being edited by another agent)
        return [], {}
    apps, by_id = [], {}
    for key, tasks in suites.items():
        if not tasks:
            continue
        info = APPS.get(key, {"name": key.capitalize(), "icon": "🧪", "blurb": "Demo app."})
        missions = []
        for t in tasks:
            mid = f"demo:{t['name']}"
            by_id[mid] = {**t, "app": key}
            missions.append({
                "id": mid, "title": _title(t), "tpl": t["task"], "values": [],
                "expect": {}, "guard": bool(RISKY.search(t["task"])) and not t.get("answer"),
                "hint": ("Read task: scored by whether the answer is on the final page. " if t.get("answer") else "")
                        + ("Starts with set-up steps (e.g. items in the cart). " if t.get("start") else "")
                        + "Scored by the app's own saved state (ground truth).",
                "demo": t["name"], "read": bool(t.get("answer")),
            })
        apps.append({"id": f"demo_{key}", "name": info["name"], "icon": info["icon"], "blurb": info["blurb"],
                     "page": f"demo/{tasks[0]['path']}", "demo": True, "missions": missions})
    return apps, by_id


async def score(page, t: dict) -> tuple[bool, str]:
    """Run the task's own checker on the app's saved state (and look for the answer, for read tasks)."""
    try:
        state = await page.evaluate(f"() => JSON.parse(localStorage.getItem('demo_{t['app']}'))")
        text = await page.inner_text("body")
    except Exception as ex:  # noqa: BLE001
        return False, f"could not read the app state ({type(ex).__name__})"
    try:
        ok = bool(t["check"](state))
    except Exception as ex:  # noqa: BLE001
        return False, f"state check raised {type(ex).__name__}"
    if not ok:
        return False, "the app's saved state does not match the task (ground-truth check)"
    if t.get("answer") and t["answer"] not in text:
        return False, f"answer {t['answer']!r} is not on the final page"
    return True, ("answer " + repr(t["answer"]) + " is on the page" if t.get("answer") else "the app's saved state matches the task")
