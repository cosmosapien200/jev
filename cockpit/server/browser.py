"""The browser JEV drives, and the cockpit's view of it.

One Chromium runs with a CDP port. The JEV MCP server attaches to it (JEV_CDP), and so does the
cockpit, which only *watches*:
  * Page.startScreencast streams JPEG frames of the page to the UI.
  * A passive, capture-phase listener reports each click / fill / select / key press (element role,
    name and box) through an exposed binding. It never adds or changes DOM nodes, so the snapshots
    JEV takes are exactly what they would be without the cockpit.
"""
from __future__ import annotations

import asyncio
import atexit
import os
import shutil
import socket
import subprocess
import tempfile

import httpx
from playwright.async_api import async_playwright

from .bus import BUS

SNIFF_JS = r"""
(() => {
  if (window.__ckSniff) return; window.__ckSniff = 1;
  const ROLE = {BUTTON:'button', A:'link', SELECT:'combobox', TEXTAREA:'textbox', OPTION:'option', SUMMARY:'button'};
  function role(el) {
    const r = el.getAttribute && el.getAttribute('role'); if (r) return r;
    if (el.tagName === 'INPUT') {
      const t = (el.type || 'text').toLowerCase();
      return {checkbox:'checkbox', radio:'radio', search:'searchbox', number:'spinbutton', submit:'button', button:'button', range:'slider'}[t] || 'textbox';
    }
    return ROLE[el.tagName] || el.tagName.toLowerCase();
  }
  function name(el) {
    const a = el.getAttribute && (el.getAttribute('aria-label') || el.getAttribute('title'));
    if (a) return a.trim().slice(0, 80);
    if (el.labels && el.labels[0]) return el.labels[0].innerText.trim().slice(0, 80);
    const lb = el.getAttribute && el.getAttribute('aria-labelledby');
    if (lb) { const n = document.getElementById(lb.split(' ')[0]); if (n) return n.innerText.trim().slice(0, 80); }
    if (el.placeholder) return el.placeholder.slice(0, 80);
    const t = (el.innerText || el.value || '').trim().replace(/\s+/g, ' ');
    return t.slice(0, 80);
  }
  function send(kind, el, value) {
    try {
      const r = el.getBoundingClientRect();
      window.__jevCockpit && window.__jevCockpit({kind, role: role(el), name: name(el), value: value == null ? '' : String(value).slice(0, 200),
        box: [r.x, r.y, r.width, r.height], vw: innerWidth, vh: innerHeight, url: location.href});
    } catch (e) {}
  }
  const CLICKABLE = 'button,a,[role=button],[role=tab],[role=option],[role=menuitem],[role=switch],[role=link],[role=checkbox],[role=radio],[role=combobox],input,select,summary,label,li';
  document.addEventListener('click', e => {
    const el = e.target.closest ? (e.target.closest(CLICKABLE) || e.target) : e.target;
    if (el.tagName === 'INPUT' && /checkbox|radio/i.test(el.type)) return; // reported by change
    if (el.tagName === 'SELECT' || el.tagName === 'INPUT' && !/submit|button/i.test(el.type)) return;
    send('click', el);
  }, {capture: true, passive: true});
  document.addEventListener('input', e => {
    let el = e.target; if (!el) return;
    if (el.isContentEditable) {
      while (el.parentElement && el.parentElement.isContentEditable) el = el.parentElement;
      send('fill', el, el.innerText.trim()); return;
    }
    if (!('value' in el) || /checkbox|radio/i.test(el.type || '') || el.tagName === 'SELECT') return;
    send('fill', el, el.value);
  }, {capture: true, passive: true});
  document.addEventListener('change', e => {
    const el = e.target; if (!el) return;
    if (el.tagName === 'SELECT') send('select', el, el.options[el.selectedIndex] ? el.options[el.selectedIndex].text : el.value);
    else if (/checkbox|radio/i.test(el.type || '')) send(el.checked ? 'check' : 'uncheck', el);
  }, {capture: true, passive: true});
  document.addEventListener('keydown', e => {
    if (e.key === 'Enter' || e.key === 'Escape') send('press', e.target, e.key);
  }, {capture: true, passive: true});
})();
"""


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class BrowserHost:
    def __init__(self, width: int = 1280, height: int = 820):
        self.w, self.h = width, height
        self.port = free_port()
        self.cdp_url = f"http://127.0.0.1:{self.port}"
        self.proc = None
        self.pw = None
        self.browser = None
        self.ctx = None
        self.page = None
        self.cdp = None
        self.profile = tempfile.mkdtemp(prefix="jev-cockpit-")
        self.frames = 0

    async def start(self):
        self.pw = await async_playwright().start()
        exe = self.pw.chromium.executable_path
        headless = os.environ.get("COCKPIT_HEADFUL", "0") != "1"
        args = [exe, f"--remote-debugging-port={self.port}", f"--user-data-dir={self.profile}",
                f"--window-size={self.w},{self.h}", "--no-first-run", "--no-default-browser-check",
                "--disable-features=Translate,MediaRouter", "--hide-scrollbars", "--force-device-scale-factor=1"]
        if headless:
            args.append("--headless=new")
        args.append("about:blank")
        self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        atexit.register(self._kill)
        for _ in range(100):
            try:
                async with httpx.AsyncClient(timeout=0.5) as c:
                    if (await c.get(self.cdp_url + "/json/version")).status_code == 200:
                        break
            except httpx.HTTPError:
                pass
            await asyncio.sleep(0.1)
        self.browser = await self.pw.chromium.connect_over_cdp(self.cdp_url)
        self.ctx = self.browser.contexts[0]
        await self.ctx.expose_binding("__jevCockpit", self._on_sniff)
        await self.ctx.add_init_script(SNIFF_JS)
        self.ctx.on("page", lambda p: asyncio.ensure_future(self._attach(p)))
        pages = [p for p in self.ctx.pages if not p.is_closed()]
        await self._attach(pages[0] if pages else await self.ctx.new_page())

    async def _attach(self, page):
        """Watch this tab: screencast + navigation events. The newest tab is the one shown."""
        if self.cdp:
            try:
                await self.cdp.send("Page.stopScreencast")
                await self.cdp.detach()
            except Exception:  # noqa: BLE001
                pass
        self.page = page
        await page.set_viewport_size({"width": self.w, "height": self.h})
        self.cdp = await self.ctx.new_cdp_session(page)
        cdp = self.cdp

        async def on_frame(p):
            try:
                await cdp.send("Page.screencastFrameAck", {"sessionId": p["sessionId"]})
            except Exception:  # noqa: BLE001
                return
            self.frames += 1
            m = p.get("metadata", {})
            BUS.emit("frame", jpeg=p["data"], w=m.get("deviceWidth", self.w), h=m.get("deviceHeight", self.h))

        cdp.on("Page.screencastFrame", lambda p: asyncio.ensure_future(on_frame(p)))
        await cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 62, "maxWidth": self.w,
                                                "maxHeight": self.h, "everyNthFrame": 1})
        page.on("framenavigated", lambda f: f == page.main_frame and BUS.emit("nav", url=f.url))
        page.on("close", lambda p: asyncio.ensure_future(self._on_close(p)))
        try:
            await page.evaluate(SNIFF_JS)  # pages that were open before the init script was added
        except Exception:  # noqa: BLE001
            pass

    async def _on_close(self, page):
        if page is self.page:
            alive = [p for p in self.ctx.pages if not p.is_closed()]
            if alive:
                await self._attach(alive[-1])

    def _on_sniff(self, source, data):
        if source.get("page") is not None and source["page"] is not self.page:
            return
        BUS.emit("dom_action", **data)

    async def clear_site_state(self, origin: str):
        """Forget what the test apps stored (sent messages, cart, ...) so every mission starts clean."""
        try:
            await self.cdp.send("Storage.clearDataForOrigin", {"origin": origin, "storageTypes": "local_storage"})
        except Exception:  # noqa: BLE001
            pass

    async def goto(self, url: str):
        await self.page.goto(url, wait_until="load")
        await self.poke()

    async def poke(self):
        """Screencast only sends frames when something repaints: send a still of the page now."""
        try:
            shot = await self.cdp.send("Page.captureScreenshot", {"format": "jpeg", "quality": 62})
            BUS.emit("frame", jpeg=shot["data"], w=self.w, h=self.h)
        except Exception:  # noqa: BLE001
            pass

    def _kill(self):
        if self.proc and self.proc.poll() is None:
            self.proc.kill()

    async def stop(self):
        try:
            if self.browser:
                await self.browser.close()
            if self.pw:
                await self.pw.stop()
        finally:
            if self.proc:
                self.proc.terminate()
                try:
                    self.proc.wait(5)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
            shutil.rmtree(self.profile, ignore_errors=True)
