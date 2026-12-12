"""Executor behaviour against the real test sites in a headless browser (no model)."""
import functools
import http.server
import json
import threading
from pathlib import Path

import pytest
import pytest_asyncio
from playwright.async_api import async_playwright

from jev.engine import Engine
from jev.executor import Executor
from jev.observer import observe

SITES = Path(__file__).resolve().parent.parent / "sites"
PORT = int(__import__("os").environ.get("JEV_TEST_PORT", "8766"))
BASE = f"http://127.0.0.1:{PORT}"


@pytest.fixture(scope="module", autouse=True)
def server():
    h = type("Q", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *a, **k: None})
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(h, directory=str(SITES)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield
    srv.shutdown()


@pytest_asyncio.fixture
async def page():
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        p = await (await b.new_context()).new_page()
        yield p
        await b.close()


async def state(page):
    return json.loads(await page.evaluate("() => localStorage.getItem('jev_state') || '{}'"))


async def test_ids_are_stable_across_observations(page):
    await page.goto(f"{BASE}/users.html")
    a, b = await observe(page), await observe(page)
    assert [e["id"] for e in a.elements] == [e["id"] for e in b.elements]
    assert a.doc and a.doc == b.doc


async def test_modal_occludes_background(page):
    await page.goto(f"{BASE}/users.html")
    ex = Executor(page)
    r = await ex.run([{"op": "click", "target": 'button "Delete" near "Carol Diaz"'}])
    assert r.ok and not r.stopped_reason
    s = await observe(page)
    names = [e["name"] for e in s.elements]
    assert "Yes, delete" in names and "Delete" not in names  # rows behind the backdrop are dropped


async def test_old_page_ids_never_hit_new_page(page):
    await page.goto(f"{BASE}/shop/index.html")
    s = await observe(page)
    search = next(e["id"] for e in s.elements if e["role"] == "searchbox")
    home = next(e["id"] for e in s.elements if e["name"] == "GadgetHub")
    ex = Executor(page)
    r = await ex.run([{"op": "fill", "id": search, "value": "mouse"},
                      {"op": "press", "id": search, "value": "Enter"},
                      {"op": "click", "id": home}], s)
    assert r.stopped_reason == "page_changed"
    assert "results.html" in page.url  # the stale id was not clicked on the new page


async def test_settle_waits_for_loading_indicator(page):
    await page.goto(f"{BASE}/shop/results.html?q=earbuds")
    await Executor(page).settle()
    s = await observe(page)
    assert any(e["name"] == "View details" for e in s.elements)


async def test_custom_combobox_select(page):
    await page.goto(f"{BASE}/flights.html")
    s = await observe(page)
    frm = next(e["id"] for e in s.elements if e["role"] == "combobox" and e["name"] == "From")
    r = await Executor(page).run([{"op": "select", "id": frm, "value": "Tokyo"}], s)
    assert not r.stopped_reason, r.steps[-1].error
    assert await page.locator("button.cb").first.inner_text() == "Tokyo Haneda (HND)"


async def test_check_is_idempotent(page):
    await page.goto(f"{BASE}/signup.html")
    ex = Executor(page)
    for _ in range(2):  # a repeated plan must not toggle the box back off
        await ex.run([{"op": "click", "target": 'checkbox "Terms of Service"', "value": "checked"}])
    assert await page.locator("#tos").is_checked()


async def test_guard_blocks_irreversible_until_confirmed(page):
    await page.goto(f"{BASE}/chat.html")
    eng = Engine(page, None, guard="block")
    acts = [{"op": "click", "target": 'button "Bob Kumar"'},
            {"op": "fill", "target": 'textbox "Write a message"', "value": "hi"},
            {"op": "click", "target": 'button "Send message"'}]
    rep = await eng.run_actions(acts)
    assert rep.status == "needs_confirmation" and not (await state(page)).get("sent")
    eng.ex.guard = "allow"
    rep = await eng.run_actions(acts[2:])
    assert rep.status == "done" and (await state(page))["sent"] == [{"to": "Bob Kumar", "text": "hi"}]


async def test_macro_full_form(page):
    from bench.tasks import TASKS
    t = next(t for t in TASKS if t["name"] == "signup_form")
    await page.goto(f"{BASE}/{t['page']}")
    rep = await Engine(page, None).run_actions(t["macro"], t["expect"])
    assert rep.status == "done" and rep.llm_calls == 0
    assert t["check"](await state(page))


async def test_select_on_link_fails_without_clicking(page):
    await page.goto(f"{BASE}/shop/product.html?id=6")
    s = await observe(page)
    cart = next(e["id"] for e in s.elements if e["name"].startswith("Cart"))
    r = await Executor(page).run([{"op": "select", "id": cart, "value": "2"}], s)
    assert r.stopped_reason == "error" and "not a dropdown" in r.steps[0].error
    assert "product.html" in page.url


async def test_transparent_custom_checkbox_is_kept(page):
    # TodoMVC-style: invisible native checkbox on top of a drawn circle; hidden panel stays hidden
    await page.set_content("""<ul><li><input class=t type=checkbox aria-label="Toggle Todo"
        style="opacity:0;position:absolute;width:40px;height:40px"><label style="padding-left:50px">write report</label></li></ul>
        <div style="opacity:0"><button>Ghost</button></div>""")
    names = [e["name"] for e in (await observe(page)).elements]
    assert "Toggle Todo" in names and "Ghost" not in names
