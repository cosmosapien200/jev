"""Render docs/explainer.html to docs/JEV_step_by_step.pdf with Playwright's Chromium."""
import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
SRC, OUT = ROOT / "docs/explainer.html", ROOT / "docs/JEV_step_by_step.pdf"


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        page = await b.new_page()
        await page.goto(SRC.as_uri())
        await page.pdf(path=str(OUT), format="A4", print_background=True,
                       display_header_footer=True, header_template="<span></span>",
                       footer_template='<div style="font-size:8px;width:100%;text-align:center;color:#888">'
                                       'JEV, step by step · <span class="pageNumber"></span>/<span class="totalPages"></span></div>',
                       margin={"top": "16mm", "bottom": "16mm", "left": "14mm", "right": "14mm"})
        await b.close()
    print(OUT)

asyncio.run(main())
