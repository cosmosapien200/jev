# JEV Flight Deck

A cockpit for watching JEV work. A frontier model (the **captain**) hands a browser chore to the JEV MCP
server in one call. Inside JEV, a 4B model on a local GPU (the **co-pilot**) plans the clicks, the skill
cache (the **autopilot**) replays routes it has already learned, and a **guard** holds irreversible
clicks until a human approves them. The cockpit shows all of this live, in the real browser, with a
receipt for every step.

Nothing is mocked. The cockpit only *observes* JEV from the outside and does not change any engine code:

| What you see | Where it comes from |
|---|---|
| Live browser | The Chromium that JEV drives, streamed over CDP (`Page.startScreencast`) |
| Highlight ring on each click or keystroke | A passive DOM listener in that browser that reports each action. It adds no DOM nodes, so JEV's page snapshots are unchanged |
| MCP calls and results | The cockpit is an ordinary MCP client of `jev.mcp_server` (stdio) |
| Co-pilot prompts and raw JSON | A pass-through proxy between JEV and `llama-server` (`/llm/*`) |
| Hangar (skills, paths, branches) | JEV's own skill cache file, read with `jev.skills` |
| "Verified" | JEV's deterministic `expect` check; in captain modes, the cockpit checks the page itself |

## Run it (live)

```bash
# 1. the co-pilot: Qwen3.5-4B on llama.cpp (port 8190), from the jev checkout
cd ../jev && uv run python -m jev.serve_model qwen3.5-4b

# 2. the cockpit (one port: UI, websocket, API, test sites, LLM proxy)
cd jev-demo/cockpit && ./run.sh            # → http://127.0.0.1:8777
```

- `JEV_ROOT` is the jev checkout whose engine the cockpit drives. It defaults to a sibling `jev/` folder
  next to this clone, or else this clone itself.
- Captain modes need `GROQ_API_KEY` (gpt-oss-120b / gpt-oss-20b) or `GEMINI_API_KEY` (Gemini Flash / Gemma).
  `run.sh` reads them from `$JEV_ROOT/.env`, then `cockpit/.env` (both git-ignored). A provider that answers "daily
  quota used up" is greyed out until the time the API names, and the UI switches to the next one. With no key, the **Local Qwen3.5-4B** provider uses the same
  llama-server as a stand-in captain.
- `COCKPIT_PORT`, `COCKPIT_LLAMA_URL` and `COCKPIT_HEADFUL=1` (show the Chromium window) are optional.
- UI development: `cd web && bun install && bun run dev` (port 5177, proxied to 8777). Build: `bun run build`.

## What to show

- **▶ Guided flight** (`G`), five real missions with captions:
  1. learn a chore;
  2. replay it on autopilot with new values (0 model calls);
  3. a hidden contact breaks the remembered path, the co-pilot recovers, and the fix is saved as a branch;
  4. the branch replays;
  5. a delete waits for a human to approve it.
- **Who flies?** (top bar):
  - **JEV direct**: the cockpit calls `jev_task` itself; deterministic.
  - **Captain + JEV**: a frontier model with the JEV tools.
  - **Captain, no JEV**: the same model with a Playwright-MCP-style browser server (`bench/baseline_mcp.py`),
    one call per click.
  Fly the same mission in each mode, and the Instruments panel and the Scorecard compare them.
- **Turbulence**: injects a cookie banner into the test page from outside, so you can watch a known route
  break and get repaired.
- **👁 buttons** on the receipt: the full prompt the 4B model saw and its grammar-constrained JSON
  answer; the captain's turns; the raw MCP results.
- **⚖ Judge's lens** (`J`): rubric badges on every panel, plus a scorecard generated from the repo's
  result files.
- **Logbook** (`L`): every flight is recorded (frames plus events) and can be replayed with a scrubber.

## Demo apps (from the jev repo)

The cockpit also lists the realistic demo apps in `jev/sites/demo/` (Mailpost, Basketly, Huddle, …) with every task
from `jev/bench/demo_tasks.py`. They are read live from JEV_ROOT, so new tasks appear without a restart. A demo flight
resets the app (`?reset`), runs the task's set-up steps (e.g. items in the cart; not counted in the flight's cost), flies
the instruction, and is then **scored with that task's own ground-truth checker** over the app's saved state (and, for
read tasks, whether the answer is on the final page). Instructions that end in a pay/delete/send/cancel step have the
guard on by default.

## Free prompts

Each app has 1–2 suggested prompts that were flown successfully on the live stack, and an optional success check
("page shows …" / "URL contains …") that is passed to JEV as `expect`. Without one, JEV stops when the model says
it is done, which a 4B model does not always do.

## Shareable flights

`?flight=<id>` opens a recorded flight directly. The receipt has **🔗 link** and **⤓ json** (every event of the flight).

## Recorded / public version

The same UI runs without a backend: it then replays recorded flights (`web/public/flights/curated`).

```bash
# pick the newest successful recording of each guided-flight step (+ one per mission), shrink the frames,
# export skills, ghosts and benchmark tiles (bench.json, built from RESULTS.md and results/)
JEV_ROOT=../../jev uv run --project ../../jev --with pillow python cockpit/scripts/curate.py
cd cockpit/web && bun run build      # dist/ is a static site: any static host works
```

To publish it on GitHub Pages: `cockpit/scripts/publish_pages.sh [repo-name]`. The jev repo is private (Pages there
needs a paid plan), so the script pushes only `dist/` to a separate **public** repo (default `jev-flight-deck`) and
turns Pages on. It refuses to publish if anything key-shaped or any value from `jev/.env` is in the build.
Live now: **https://cosmosapien200.github.io/jev-flight-deck/** (replay only; re-run the script to update it).

## Layout

```
server/app.py          FastAPI: UI, /ws events, /api/*, /sites/* (test apps + turbulence), /llm/* (co-pilot tap)
server/browser.py      shared Chromium over CDP: screencast + passive action sniffer
server/pilot.py        missions: direct jev_task, captain loop (Groq / Gemini / local), guard handshake
server/mcp_proc.py     long-lived MCP stdio client (jev.mcp_server or bench.baseline_mcp)
server/skills_view.py  hangar view of JEV's skill cache; branch points; autopilot prediction
server/report_parse.py JEV tool results → receipt lines
server/bus.py          event bus + flight recorder (flights/*.jsonl)
missions.json          apps, preset chores with editable values, guided-flight script
web/src/derive.ts      one pure function: event list → everything the UI shows (live and replay)
```
