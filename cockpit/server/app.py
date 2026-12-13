"""JEV Flight Deck server.

    JEV_ROOT=/path/to/jev ./cockpit/run.sh       (see cockpit/README.md)

One port serves everything: the UI, the websocket event stream, the REST API, the test websites JEV
works on, and a pass-through to the local model server (the "LLM tap") that lets the cockpit show
every prompt and answer of the 4B co-pilot.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path

HERE = Path(__file__).resolve().parent
COCKPIT = HERE.parent
JEV_ROOT = Path(os.environ.get("JEV_ROOT", COCKPIT.parent.parent / "jev")).resolve()
sys.path.insert(0, str(JEV_ROOT))  # the engine the cockpit observes, not the copy next to it

import httpx  # noqa: E402
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect  # noqa: E402
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

from .browser import BrowserHost  # noqa: E402
from .bus import BUS, FLIGHTS  # noqa: E402
from .pilot import probe_quotas, provider_status, PROVIDERS, Cockpit  # noqa: E402

PORT = int(os.environ.get("COCKPIT_PORT", "8777"))
LLAMA = os.environ.get("COCKPIT_LLAMA_URL", "http://127.0.0.1:8190").rstrip("/")
STATE = COCKPIT / "state"
SITE_BASE = f"http://127.0.0.1:{PORT}/sites"
TURB = {"kind": None}
CP: Cockpit | None = None
BROWSER: BrowserHost | None = None


@asynccontextmanager
async def lifespan(app):
    global CP, BROWSER
    STATE.mkdir(parents=True, exist_ok=True)
    BROWSER = BrowserHost()
    try:
        await BROWSER.start()
    except Exception:
        await BROWSER.stop()
        raise
    CP = Cockpit(JEV_ROOT, STATE, BROWSER, SITE_BASE, f"http://127.0.0.1:{PORT}/llm")
    async def first_page():  # the server must be listening before the browser can load from it
        await asyncio.sleep(0.5)
        try:
            await BROWSER.goto(f"{SITE_BASE}/welcome.html")
        except Exception:  # noqa: BLE001
            pass
        BUS.emit("system", text=f"cockpit ready; engine at {JEV_ROOT}")
    asyncio.create_task(first_page())

    # one 1-token probe per Groq key and model at startup catches spent daily quotas and bad keys; a quota that runs out
    # mid-demo makes the pool (keys.py) move on to the next key; only when all keys are out is the captain unavailable
    asyncio.create_task(probe_quotas())
    try:
        yield
    finally:
        await CP.stop()
        await BROWSER.stop()


app = FastAPI(lifespan=lifespan, title="JEV Flight Deck")


# ---------------------------------------------------------------------------- state
async def health() -> dict:
    ok = False
    try:
        async with httpx.AsyncClient(timeout=1.0) as c:
            ok = (await c.get(LLAMA + "/health")).status_code == 200
    except httpx.HTTPError:
        pass
    return {"copilot": ok, "copilot_url": LLAMA,
            "providers": {k: provider_status(k) for k in PROVIDERS},
            "engine": str(JEV_ROOT), "turbulence": TURB["kind"]}


async def hello() -> dict:
    return {"type": "hello", "missions": CP.all_missions(), "skills": CP.skills.view(), "ghosts": CP.ghosts(),
            "health": await health(), "current": CP.current, "busy": CP.lock.locked(),
            "pending_guard": bool(CP.pending_confirm), "ts": round(time.time() * 1000),
            "url": (BROWSER.page.url if BROWSER.page else "")}


@app.get("/api/state")
async def api_state():
    return JSONResponse(await hello())


@app.websocket("/ws")
async def ws(sock: WebSocket):
    await sock.accept()
    q = BUS.subscribe()
    try:
        await sock.send_text(json.dumps(await hello()))
        if BUS.last_frame:
            await sock.send_text(json.dumps(BUS.last_frame))
        await BROWSER.poke()
        while True:
            ev = await q.get()
            await sock.send_text(json.dumps(ev, default=str))
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        BUS.unsubscribe(q)


# ---------------------------------------------------------------------------- actions
@app.post("/api/run")
async def api_run(req: Request):
    body = await req.json()
    if CP.lock.locked():
        raise HTTPException(409, "a mission is already flying")
    if body.get("mode") in ("captain", "baseline"):
        key = body.get("provider", "groq")
        if key not in PROVIDERS:
            raise HTTPException(400, f"unknown captain {key!r}")
        st = provider_status(key)
        if not st["ready"]:
            raise HTTPException(400, f"{st['label']}: {st['note']}. Pick another captain, or fly JEV direct.")

    async def go():
        try:
            await CP.run(body)
        except Exception as ex:  # noqa: BLE001
            BUS.emit("error", text=str(ex)[:300])
    asyncio.create_task(go())
    return {"ok": True}


@app.post("/api/confirm")
async def api_confirm(req: Request):
    body = await req.json()
    return {"ok": CP.confirm(bool(body.get("approve")))}


@app.post("/api/reset")
async def api_reset(req: Request):
    body = await req.json()
    if CP.lock.locked():
        raise HTTPException(409, "wait for the mission to land")
    if body.get("skills", True):
        CP.skills.forget(body.get("key"))
        await CP.reload_skills()
    if body.get("ghosts"):
        CP.ghosts_file.unlink(missing_ok=True)
    BUS.emit("skills", skills=CP.skills.view())
    BUS.emit("system", text="hangar cleared" if not body.get("key") else "skill forgotten")
    return {"ok": True}


@app.post("/api/turbulence")
async def api_turbulence(req: Request):
    body = await req.json()
    TURB["kind"] = body.get("kind") or None
    BUS.emit("turbulence", kind=TURB["kind"])
    return {"ok": True}


@app.get("/api/health")
async def api_health():
    return await health()


# ---------------------------------------------------------------------------- LLM tap
@app.get("/llm/health")
async def llm_health():
    try:
        async with httpx.AsyncClient(timeout=1.0) as c:
            r = await c.get(LLAMA + "/health")
        return Response(r.content, r.status_code, media_type="application/json")
    except httpx.HTTPError:
        return Response('{"status":"unreachable"}', 503, media_type="application/json")


@app.post("/llm/v1/chat/completions")
async def llm_chat(req: Request):
    body = await req.json()
    seq = CP.local_calls + 1
    CP.local_calls = seq
    msgs = [{"role": m.get("role"), "content": m.get("content") if isinstance(m.get("content"), str) else "(multimodal)"}
            for m in body.get("messages", [])]
    BUS.emit("llm_start", seq=seq)
    t0 = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=300) as c:
            r = await c.post(LLAMA + "/v1/chat/completions", json=body)
    except httpx.HTTPError as ex:
        BUS.emit("llm_call", seq=seq, ok=False, error=f"{type(ex).__name__}", messages=msgs, raw="", ms=0)
        return Response(json.dumps({"error": str(ex)}), 502, media_type="application/json")
    ms = round((time.perf_counter() - t0) * 1000)
    raw, usage = "", {}
    try:
        d = r.json()
        raw = d["choices"][0]["message"]["content"]
        usage = d.get("usage") or {}
    except Exception:  # noqa: BLE001
        raw = r.text[:4000]
    CP.local_tokens[0] += usage.get("prompt_tokens", 0)
    CP.local_tokens[1] += usage.get("completion_tokens", 0)
    schema = (((body.get("response_format") or {}).get("json_schema") or {}).get("schema"))
    ids = []
    try:
        ids = schema["properties"]["actions"]["items"]["properties"]["id"]["enum"]
    except (KeyError, TypeError):
        pass
    BUS.emit("llm_call", seq=seq, ok=r.status_code == 200, messages=msgs, raw=raw, ms=ms,
             prompt_tokens=usage.get("prompt_tokens", 0), output_tokens=usage.get("completion_tokens", 0),
             grammar_ids=len(ids))
    return Response(r.content, r.status_code, media_type="application/json")


# ---------------------------------------------------------------------------- test websites
TURB_JS = (HERE / "turbulence.js")
WELCOME = (HERE / "welcome.html")


@app.get("/sites/{path:path}")
async def sites(path: str):
    if path == "welcome.html":
        return FileResponse(WELCOME)
    if path == "__turbulence.js":
        return FileResponse(TURB_JS, media_type="text/javascript")
    f = (JEV_ROOT / "sites" / path).resolve()
    if not str(f).startswith(str((JEV_ROOT / "sites").resolve())) or not f.is_file():
        raise HTTPException(404)
    if f.suffix == ".html" and TURB["kind"]:
        html = f.read_text()
        tag = f'<script src="/sites/__turbulence.js" data-kind="{TURB["kind"]}"></script>'
        html = html.replace("</body>", tag + "</body>") if "</body>" in html else html + tag
        return HTMLResponse(html, headers={"Cache-Control": "no-store"})
    return FileResponse(f, headers={"Cache-Control": "no-store"})


# ---------------------------------------------------------------------------- recordings + UI
FLIGHTS.mkdir(parents=True, exist_ok=True)
app.mount("/flights", StaticFiles(directory=FLIGHTS), name="flights")
DIST = COCKPIT / "web" / "dist"


@app.get("/{path:path}")
async def ui(path: str):
    if not DIST.exists():
        return HTMLResponse("<h1>JEV Flight Deck</h1><p>UI not built: <code>cd cockpit/web && bun run build</code></p>")
    f = (DIST / path).resolve()
    if path and f.is_file() and str(f).startswith(str(DIST)):
        # hashed bundles can be cached forever; everything else is revalidated so a reload shows the latest build
        immutable = path.startswith("assets/")
        return FileResponse(f, headers={"Cache-Control": "public, max-age=31536000, immutable" if immutable else "no-cache"})
    return FileResponse(DIST / "index.html", headers={"Cache-Control": "no-cache"})


def main():
    import uvicorn
    uvicorn.run(app, host=os.environ.get("COCKPIT_HOST", "127.0.0.1"), port=PORT, log_level="warning", timeout_graceful_shutdown=2)


if __name__ == "__main__":
    main()
