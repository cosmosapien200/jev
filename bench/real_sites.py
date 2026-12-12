"""Smoke test of the direct path on real public websites (needs internet, no local model).

usage: uv run python -m bench.real_sites [-v]

Each scenario is ONE semantic batch, the way a big model would send it through jev_act,
plus a deterministic expectation. Real sites change, so a failure here can be site drift.
"""
from __future__ import annotations

import asyncio
import json
import sys
import time

from playwright.async_api import async_playwright

from jev.engine import Engine
from jev.observer import approx_tokens, instrument, observe, render

SCENARIOS = [
    dict(name="wikipedia_search", url="https://en.wikipedia.org/wiki/Main_Page",
         actions=[{"op": "fill", "target": 'searchbox "Search Wikipedia"', "value": "Alan Turing"},
                  {"op": "press", "target": 'searchbox "Search Wikipedia"', "value": "Enter"}],
         expect={"url": "Alan_Turing", "text": "Turing machine"}),
    dict(name="todomvc_add_complete_filter", url="https://demo.playwright.dev/todomvc/",
         actions=[{"op": "fill", "target": 'textbox "What needs to be done?"', "value": "buy milk"},
                  {"op": "press", "target": 'textbox "What needs to be done?"', "value": "Enter"},
                  {"op": "fill", "target": 'textbox "What needs to be done?"', "value": "write report"},
                  {"op": "press", "target": 'textbox "What needs to be done?"', "value": "Enter"},
                  {"op": "fill", "target": 'textbox "What needs to be done?"', "value": "call Ann"},
                  {"op": "press", "target": 'textbox "What needs to be done?"', "value": "Enter"},
                  {"op": "check", "target": 'checkbox "Toggle Todo" near "write report"'},
                  {"op": "click", "target": 'link "Completed"'}],
         expect={"text": "write report", "not_text": "buy milk", "url": "#/completed"}),
]


async def main(verbose: bool):
    rows = []
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        for sc in SCENARIOS:
            ctx = await b.new_context(locale="en-US")
            await instrument(ctx)
            page = await ctx.new_page()
            await page.goto(sc["url"], wait_until="domcontentloaded")
            snap = await observe(page)
            eng = Engine(page, None)  # no model: pure deterministic resolution
            t0 = time.perf_counter()
            rep = await eng.run_actions(sc["actions"], sc["expect"], repair=False)
            row = {"scenario": sc["name"], "status": rep.status, "seconds": round(time.perf_counter() - t0, 2),
                   "actions": len(sc["actions"]), "elements_on_start_page": len(snap.elements),
                   "compact_obs_tokens": approx_tokens(render(snap, None, 80)), "reason": rep.reason[:120]}
            rows.append(row)
            print(json.dumps(row))
            if verbose:
                for a in rep.actions:
                    print("   ", a[:150])
            await page.context.close()
        await b.close()
    return rows


if __name__ == "__main__":
    from pathlib import Path
    out = asyncio.run(main("-v" in sys.argv))
    p = Path(__file__).resolve().parent.parent / "results" / "real_sites.json"
    p.write_text(json.dumps(out, indent=1))
    print("saved", p)
