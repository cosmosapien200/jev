"""Skill cache with several paths, on the messenger site (only 4 contacts listed, the rest need a search).

A scripted stand-in model plays the local planner so the test is deterministic and needs no GPU.
The sequence checks: learn a path -> it fails for a hidden contact without doing anything -> the
model learns the search path -> that path replays with no model call -> a replay that fails partway
(a popup appears) keeps its done steps, and the saved path includes them.
"""
import re

import pytest

from jev.engine import Engine
from jev.llm import LLMCall
from jev.skills import SkillCache

from test_browser import BASE, page, server, state  # noqa: F401  (fixtures)


class ScriptedModel:
    """Reads the compact page the engine sends and answers like a sensible planner would."""

    def __init__(self):
        self.calls = []

    async def chat_json(self, messages, schema):
        user = messages[-1]["content"]
        text, to = re.findall(r'"([^"]+)"', user.split("\n")[0])
        page_txt = user.split("PAGE:")[1]
        ids = {(role, name): i for i, role, name in re.findall(r'\[(\w+)\] (\w+) "([^"]*)"', page_txt)}
        if (b := ids.get(("button", "Got it"))):
            out = {"actions": [{"op": "click", "id": b, "value": ""}], "status": "continue"}
        elif f"Chat with {to}" in page_txt and (box := ids.get(("textbox", "Write a message"))):
            out = {"actions": [{"op": "fill", "id": box, "value": text},
                               {"op": "click", "id": ids[("button", "Send message")], "value": ""}], "status": "done"}
        elif (b := ids.get(("button", to))):
            out = {"actions": [{"op": "click", "id": b, "value": ""}], "status": "continue"}
        else:
            out = {"actions": [{"op": "fill", "id": ids[("searchbox", "Search contacts")], "value": to}],
                   "status": "continue"}
        self.calls.append(LLMCall(out, 0, 0, 0, 0, 0))
        return self.calls[-1]


async def send(page, skills, model, text, to, url="messenger.html"):
    await page.goto(f"{BASE}/{url}")
    await page.evaluate("localStorage.clear()")
    n = len(model.calls)
    rep = await Engine(page, model, skills=skills).run_task(
        f'Send the message "{text}" to "{to}"', expect={"text": f"You: {text}"})
    sent = (await state(page)).get("sent", [])
    return rep, len(model.calls) - n, sent


def paths(skills):
    (sk,) = skills.skills.values()
    return [[(s["op"], s["key"][1] if s.get("key") else "") for s in v["steps"]] for v in sk["variants"]]


async def test_paths_are_learned_tried_in_order_and_completed_after_partial_replay(page):
    skills, model = SkillCache(), ScriptedModel()

    # 1. Bob is listed: the model clicks him directly; that path is remembered
    rep, calls, sent = await send(page, skills, model, "hi", "Bob Kumar")
    assert rep.status == "done" and calls == 2 and sent == [{"to": "Bob Kumar", "text": "hi"}]
    assert paths(skills) == [[("click", "{1}"), ("fill", "Write a message"), ("click", "Send message")]]

    # 2. Tara is not listed: the remembered path fails at step 1 without touching the page,
    #    the model searches for her, and the search path is remembered first
    rep, calls, sent = await send(page, skills, model, "yo", "Tara Silva")
    assert rep.status == "done" and calls > 0 and sent == [{"to": "Tara Silva", "text": "yo"}]
    assert "after 0 of 3 steps" in " ".join(rep.actions)
    assert paths(skills)[0] == [("fill", "Search contacts"), ("click", "{1}"),
                                ("fill", "Write a message"), ("click", "Send message")]
    assert len(paths(skills)) == 2

    # 3 + 4. the search path now works for hidden AND listed contacts, with no model call
    for to in ("Priya Nair", "Dan Wu"):
        rep, calls, sent = await send(page, skills, model, "hey", to)
        assert rep.used_cache and calls == 0 and sent == [{"to": to, "text": "hey"}], rep.actions

    # 5. a one-time popup covers the chat: replay fails partway (after search + click),
    #    the model continues from there (it is told what was done) and only closes the popup
    #    and sends. The saved path must include the replayed steps.
    rep, calls, sent = await send(page, skills, model, "late", "Bob Kumar", "messenger.html?tip=1")
    assert rep.status == "done" and not rep.used_cache and sent == [{"to": "Bob Kumar", "text": "late"}]
    assert "after 2 of 4 steps" in " ".join(rep.actions)
    assert "already done, by replaying" in model.calls[-calls].user
    assert paths(skills)[0] == [("fill", "Search contacts"), ("click", "{1}"), ("click", "Got it"),
                                ("fill", "Write a message"), ("click", "Send message")]
    assert len(paths(skills)) == 3

    # 6. the popup path replays with no model call when the popup shows up...
    rep, calls, sent = await send(page, skills, model, "again", "Mona Ito", "messenger.html?tip=1")
    assert rep.used_cache and calls == 0 and sent == [{"to": "Mona Ito", "text": "again"}], rep.actions

    # 7. ...and also when it doesn't: the "Got it" click was inside a dialog, so it is optional
    rep, calls, sent = await send(page, skills, model, "bye", "Omar Wu")
    assert rep.used_cache and calls == 0 and sent == [{"to": "Omar Wu", "text": "bye"}], rep.actions
    assert any("optional popup step" in a or "skipped" in a for a in rep.actions), rep.actions
