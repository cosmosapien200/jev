"""Skill cache: which page a path belongs to, and what happens when a replay fails.

Site: sites/portal.html. Two screens use the same task words but different controls:
  Orders     searchbox "Search orders" + button "Go"
  Customers  textbox "Customer name" + button "Look up"
Screens are hash routes (#/orders, #/customers); with ?mode=spa the same URL shows either screen.
A scripted stand-in model plays the local planner (deterministic, no GPU), and counts its calls.
"""
import json
import re

from jev.engine import Engine
from jev.executor import BatchResult
from jev.llm import LLMCall
from jev.skills import MAX_FAILS, SkillCache, fingerprint, same_screen, site_key

from test_browser import BASE, page, server, state  # noqa: F401  (fixtures)

TASK = 'Find "{}"'


class PortalModel:
    """Fills the visible search field and clicks the visible submit button, whatever they are called."""

    def __init__(self):
        self.calls = []

    async def chat_json(self, messages, schema):
        user = messages[-1]["content"]
        q = re.findall(r'"([^"]+)"', user.split("\n")[0])[0]
        els = re.findall(r'\[(\w+)\] (\w+) "([^"]*)"', user.split("PAGE:")[1])
        field = next(i for i, role, _ in els if role in ("searchbox", "textbox"))
        button = next(i for i, role, name in els if role == "button" and name not in ("Orders", "Customers"))
        out = {"actions": [{"op": "fill", "id": field, "value": q}, {"op": "click", "id": button, "value": ""}],
               "status": "done", "success_text": ""}
        self.calls.append(LLMCall(out, 0, 0, 0, 0, 0))
        return self.calls[-1]


async def find(page, skills, model, q, url=None, llm=True):
    if url:
        await page.goto(f"{BASE}/{url}")
        await page.evaluate("localStorage.clear()")
    else:
        await page.evaluate("localStorage.clear()")
    n = len(model.calls)
    eng = Engine(page, model if llm else None, skills=skills)
    rep = await eng.run_task(TASK.format(q), expect={"text": f"for {q}"})
    return rep, len(model.calls) - n, (await state(page)).get("searched", [])


def steps_of(skills, key_part):
    (k,) = [k for k in skills.skills if key_part in k]
    return [[(s["op"], s["key"][1]) for s in v["steps"]] for v in skills.skills[k]["variants"]]


# ------------------------------------------------------------------ page identity (no browser)

def test_site_key_normalises_the_page_and_keeps_hash_routes():
    assert site_key("http://H.com:8080/app/index.html?x=1") == site_key("http://h.com:8080/app/") == "h.com:8080/app"
    assert site_key("http://h.com/") == site_key("http://h.com") == site_key("http://h.com/index.html") == "h.com/"
    assert site_key("http://h.com/a#/users") != site_key("http://h.com/a#/settings")
    assert site_key("http://h.com/a#section-2") == site_key("http://h.com/a")  # in-page anchor, not a route
    assert site_key("http://h.com/a.html") != site_key("http://h.com/b.html")


def test_same_screen_rules():
    orders = {"title": "portal", "heads": ["orders"]}
    assert same_screen(orders, {"title": "portal", "heads": ["orders"]})
    assert same_screen(orders, {"title": "portal", "heads": ["orders", "tip"]})      # a popup adds a heading
    assert not same_screen(orders, {"title": "portal", "heads": ["customers"]})     # another screen
    assert not same_screen(orders, {"title": "login", "heads": ["orders"]})          # another page title
    assert same_screen(None, orders) and same_screen(orders, {"title": "portal", "heads": []})


def test_failed_paths_move_back_and_are_forgotten_after_repeated_failures(tmp_path):
    sc = SkillCache(tmp_path / "s.json")
    url, task = "http://h/p.html", 'Find "x"'
    sc.store(url, task, [{"op": "click", "value": "", "key": ("button", "A", "")}])
    sc.store(url, task, [{"op": "click", "value": "", "key": ("button", "B", "")}])  # B is first now
    first = lambda: [s[0]["key"][1] for s in sc.lookup_all(url, task)]
    assert first() == ["B", "A"]
    sc.record(url, task, won=1, failed=[0])          # B failed, then A worked
    assert first() == ["A", "B"]
    sc.record(url, task, failed=[1])                 # B fails again: MAX_FAILS in a row -> deleted
    assert MAX_FAILS == 2 and first() == ["A"]
    assert json.loads((tmp_path / "s.json").read_text())  # persisted
    sc.record(url, task, failed=[0]); sc.record(url, task, won=0)  # one failure, then a win: count reset
    sc.record(url, task, failed=[0])
    assert first() == ["A"]


def test_corrupt_or_old_cache_files_never_break_a_task(tmp_path):
    p = tmp_path / "s.json"
    p.write_text("{not json")
    assert SkillCache(p).lookup("http://h/p.html", 'Find "x"') is None
    old = {"h/p.html::find {0}": {"steps": [{"op": "click", "value": "", "key": ["button", "Go", ""]}]}}
    p.write_text(json.dumps(old))
    assert SkillCache(p).lookup("http://h/p.html", 'Find "y"')[0]["key"] == ("button", "Go", "")


def test_forget_one_page():
    sc = SkillCache()
    sc.store("http://h/a.html", 'Find "x"', [{"op": "click", "value": "", "key": ("button", "Go", "")}])
    sc.store("http://h/b.html", 'Find "x"', [{"op": "click", "value": "", "key": ("button", "Go", "")}])
    assert sc.forget("http://h/a.html") == 1
    assert sc.lookup("http://h/a.html", 'Find "y"') is None and sc.lookup("http://h/b.html", 'Find "y"')


# ------------------------------------------------------------------ in the browser

async def test_same_words_on_different_pages_learn_and_replay_different_paths(page):
    skills, model = SkillCache(), PortalModel()
    # learn on each page: the orders path must NOT be replayed on the customers page
    rep, calls, done = await find(page, skills, model, "A-17", "portal.html#/orders")
    assert rep.status == "done" and calls == 1 and done == [{"view": "orders", "q": "A-17"}]
    rep, calls, done = await find(page, skills, model, "Ann Lee", "portal.html#/customers")
    assert rep.status == "done" and calls == 1 and not rep.used_cache
    assert done == [{"view": "customers", "q": "Ann Lee", "archived": False}]
    assert len(skills.skills) == 2
    assert steps_of(skills, "#/orders") == [[("fill", "Search orders"), ("click", "Go")]]
    assert steps_of(skills, "#/customers") == [[("fill", "Customer name"), ("click", "Look up")]]
    # each page replays its own path with no model call
    for url, q, view in (("portal.html#/customers", "Bo Chen", "customers"), ("portal.html#/orders", "B-2", "orders")):
        rep, calls, done = await find(page, skills, model, q, url)
        assert rep.used_cache and calls == 0 and done[0]["view"] == view and done[0]["q"] == q, rep.actions


async def test_one_url_two_screens_only_replays_the_path_of_the_matching_screen(page):
    skills, model = SkillCache(), PortalModel()
    rep, calls, _ = await find(page, skills, model, "A-1", "portal.html?mode=spa")          # orders screen
    assert calls == 1
    await page.click("#nav-c")                                                              # same URL, customers
    assert page.url.endswith("portal.html?mode=spa")
    assert skills.lookup_all(page.url, TASK.format("x"), fingerprint(await Engine(page).ex.observe())) == []
    rep, calls, done = await find(page, skills, model, "Ann Lee")
    assert rep.status == "done" and calls == 1 and not rep.used_cache, rep.actions          # model, not the orders path
    assert done[0]["view"] == "customers" and done[0]["q"] == "Ann Lee"
    # both screens now replay their own path from the same URL
    rep, calls, done = await find(page, skills, model, "Bo Chen")
    assert rep.used_cache and calls == 0 and done[0]["view"] == "customers", rep.actions
    await page.click("#nav-o")
    rep, calls, done = await find(page, skills, model, "B-9")
    assert rep.used_cache and calls == 0 and done == [{"view": "orders", "q": "B-9"}], rep.actions


async def test_replay_that_fails_partway_falls_back_to_the_model_and_relearns(page):
    skills, model = SkillCache(), PortalModel()
    await find(page, skills, model, "A-1", "portal.html#/orders")
    # the site renamed "Go" to "Search": the replay fills the box, then cannot find "Go"
    rep, calls, done = await find(page, skills, model, "A-2", "portal.html?rename=1#/orders")
    assert rep.status == "done" and calls == 1 and not rep.used_cache, rep.actions
    assert "after 1 of 2 steps" in " ".join(rep.actions) and "falling back to the planner" in " ".join(rep.actions)
    assert "already done, by replaying" in model.calls[-1].user
    assert done == [{"view": "orders", "q": "A-2"}]
    assert steps_of(skills, "#/orders") == [[("fill", "Search orders"), ("click", "Search")],
                                            [("fill", "Search orders"), ("click", "Go")]]
    # the new path replays with no model call; the old one is tried no more while the new one works
    rep, calls, done = await find(page, skills, model, "A-3", "portal.html?rename=1#/orders")
    assert rep.used_cache and calls == 0 and done == [{"view": "orders", "q": "A-3"}]


async def test_replay_whose_result_is_not_seen_on_the_page_falls_back_to_the_model(page, monkeypatch):
    skills, model = SkillCache(), PortalModel()
    await find(page, skills, model, "A-1", "portal.html#/orders")
    await page.goto(f"{BASE}/portal.html#/orders")
    eng = Engine(page, model, skills=skills)
    real_run, n = eng.ex.run, {"replays": 0}

    async def run(actions, snap=None, **kw):
        if kw.get("stop_on_page_change") is False:  # the cache replay: pretend it ran but the app ignored it
            n["replays"] += 1
            return BatchResult()
        return await real_run(actions, snap, **kw)
    monkeypatch.setattr(eng.ex, "run", run)
    await page.evaluate("localStorage.clear()")
    rep = await eng.run_task(TASK.format("A-5"), expect={"text": "for A-5"})
    assert n["replays"] == 1 and rep.status == "done" and not rep.used_cache and rep.llm_calls == 1, rep.actions
    assert "text \"for A-5\" not on page" in " ".join(rep.actions)
    assert (await state(page))["searched"] == [{"view": "orders", "q": "A-5"}]


async def test_replay_that_crashes_falls_back_to_the_model(page, monkeypatch):
    skills, model = SkillCache(), PortalModel()
    await find(page, skills, model, "A-1", "portal.html#/orders")
    await page.goto(f"{BASE}/portal.html#/orders")
    eng = Engine(page, model, skills=skills)
    real_run = eng.ex.run

    async def run(actions, snap=None, **kw):
        if kw.get("stop_on_page_change") is False:
            raise RuntimeError("browser hiccup")
        return await real_run(actions, snap, **kw)
    monkeypatch.setattr(eng.ex, "run", run)
    await page.evaluate("localStorage.clear()")
    rep = await eng.run_task(TASK.format("A-6"), expect={"text": "for A-6"})
    assert rep.status == "done" and rep.llm_calls == 1 and "replay crashed" in " ".join(rep.actions)
    assert (await state(page))["searched"] == [{"view": "orders", "q": "A-6"}]
    rec = next(iter(skills.skills.values()))["variants"]
    assert rec[0]["fails"] == 0 and len(rec) == 1  # the model's run re-stored the same path, clean


async def test_failed_replay_without_a_model_fails_cleanly(page):
    skills, model = SkillCache(), PortalModel()
    await find(page, skills, model, "A-1", "portal.html#/orders")
    rep, calls, done = await find(page, skills, model, "A-2", "portal.html?rename=1#/orders", llm=False)
    assert rep.status == "fail" and "no model" in rep.reason and calls == 0
    rep, _, _ = await find(page, SkillCache(), model, "A-2", "portal.html#/orders", llm=False)
    assert rep.status == "fail" and "no cached path" in rep.reason
