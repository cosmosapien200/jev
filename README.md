# JEV: Lightweight Browser Execution Engine (prototype)

JEV is an execution layer that lets a big model (such as Claude) drive a browser with **one coarse tool call per
task** instead of one tool call per click. Routine work runs locally: deterministic resolution first, a small local
model only when needed, and cached skills that replay with no inference at all.

```
 big model ──(1 call)──► jev_act  [semantic batch: button "Send" near "Bob"] ──► resolver ──► Playwright
           └─(1 call)──► jev_task "Send "hi" to "Bob""  ──► skill cache hit? ──► replay (0 inference)
                                                         └─► local model plans batches ──► executor
                                                                  ▲  compact snapshot (role/name/context)
                                                                  └── audit + deterministic verify
```

Results are in [RESULTS.md](RESULTS.md) (generated from `results/`). A step-by-step walkthrough of the engine is in
[ARCHITECTURE.md](ARCHITECTURE.md). Per-step logs of every Qwen3.5-4B run (prompt in, JSON out, what executed) are in
[results/traces/qwen3.5-4b/INDEX.md](results/traces/qwen3.5-4b/INDEX.md). Recommended executor model: **Qwen3.5-4B**.

## What changed from the original proposal, and why

| Proposal | Prototype | Why |
|---|---|---|
| Big model delegates; small model always generates the actions | **Three paths, cheapest first:** (1) the big model sends *semantic* actions (`button "Send" near "Bob"`), resolved deterministically with **no inference**; (2) **skill cache** replays earlier successful runs with new parameters, also **no inference**; (3) the local model plans only when the first two can't | Most routine steps need no model at all. The local model is a fallback, not the hot path. |
| Accessibility tree via CDP | One `page.evaluate()` walker: role, accessible name, **disambiguating context** (table row, card heading, dialog, fieldset), state, **occlusion** | ~5–20 ms per snapshot; the context makes duplicates like two "Delete" buttons unambiguous; elements under a modal backdrop are dropped |
| Element ids per observation | **Stable ids** (`data-jev-id`) plus a **per-document token** | Ids survive re-renders, so a batch stays valid after a dropdown opens; an id from the old page can never hit an element on the new one |
| Model must emit valid JSON | **Grammar-constrained decoding** whose `id` field is an *enum of the ids on the page* | Invalid JSON and hallucinated targets are impossible by construction |
| State Verifier (often another model call) | Caller gives `expect` (`text` / `url` / `not_text`), checked **deterministically** | Verification costs no inference |
| — | **Plan audit**: every quoted value in the task must be used before a commit button (save/submit/send/add to cart…) is clicked; if not, the commit is held back and the model re-plans | Catches "forgot the quantity field" before the irreversible click, not after |
| Conditional re-observation | Event-driven **settle** (MutationObserver quiet window), navigation tracking, **loading-indicator wait**, "page unchanged? wait before re-planning" | No fixed sleeps; no inference wasted on a page that is still loading |
| Low-level action vocabulary | High-level **`select` macro** works on native *and* custom ARIA dropdowns; obvious model slips are normalized (`click checkbox "checked"` → idempotent `check`) | Moves work from the model into deterministic code |
| Authorization for sensitive operations | **Irreversible-action guard** (send/delete/pay/…): blocked until `jev_confirm` | Safe default for an agent tool |
| — | **MCP server** (`jev_open / jev_observe / jev_act / jev_task / jev_confirm`) | Any MCP agent can use JEV directly |

## Layout

```
jev/snapshot.js     in-page observer (one evaluate): roles, names, context, state, occlusion, doc token
jev/observer.py     Snapshot, compact rendering + relevance filter (compressor), diff
jev/resolver.py     semantic target -> element id (role/name/near scoring, ambiguity reports)
jev/executor.py     Playwright execution: settle, self-healing, custom select, guard, expectations
jev/planner.py      local-model planner: prompt + per-page JSON schema (id enum)
jev/engine.py       run_task (delegated goal) and run_actions (semantic batch + local repair), plan audit
jev/skills.py       parameterized skill cache
jev/llm.py          llama.cpp (OpenAI API + json_schema) and Ollama clients
jev/serve_model.py  llama.cpp launcher with tuned presets for each candidate model
jev/mcp_server.py   MCP server
sites/              controlled demo website (9 apps plus an adversarial page); bench/tasks.py: 13 scenarios
bench/run.py        benchmark harness; bench/sweep.sh: all models; bench/report.py: tables
tests/              unit, browser and MCP end-to-end tests
```

## Run it

Full installation guide (llama.cpp, model download, troubleshooting): [INSTALL.md](INSTALL.md).
Short version: `./scripts/setup.sh`

```bash
cd jev
uv sync && uv run playwright install chromium
uv run pytest -q                                          # unit + browser + MCP e2e (no model needed)

# deterministic direct path, no model needed except for repairs
uv run python -m bench.run --configs macro -v

# local model: list the presets, then benchmark one (the harness starts and stops llama-server)
uv run python -m jev.serve_model --list
uv run python -m bench.run --preset qwen3.5-4b --configs step_full,batch,cache --reps 3 --trace results/traces/qwen3.5-4b -v
./bench/sweep.sh ministral3-3b qwen3.5-4b gemma4-e4b qwen3.5-9b qwen4-35b-a3b
uv run python -m bench.report results/sweep/*.json
```

### Open the demo cockpit

The cockpit gives you a local task runner, a live browser screenshot, a step-by-step action receipt,
an approval handoff for consequential actions, and controls for saved skills. It binds only to
`127.0.0.1` and serves the cockpit and local fixture pages. It uses Ollama by default and expects
`qwen3.5:4b`; select an installed model with `JEV_LLM=ollama:<model>`.

```bash
cd jev
JEV_LLM=ollama:qwen3.5:4b uv run python -m jev.demo
# Or install the project and run: uv run jev-demo
```

The UI opens at `http://127.0.0.1:8767`. Choose a seeded scenario or enter a task for one of the
local fixture pages. The delete and messaging examples pause before sending/deleting; approve in
the cockpit to continue. The adversarial scenario includes a page note attempting to redirect the
task; JEV's planner is instructed to treat page content as untrusted and the result is checked
against the fixture's ground-truth state. Each cockpit session writes a flushed JSONL log under
`results/logs/jev/`. Saved workflows can be inspected, replayed with new parameter values, paused,
renamed, or deleted in the cockpit. A redacted, downloadable JSON action receipt is saved under
`results/receipts/`; message and secret field contents are omitted from the receipt by default.

### Compare execution paths

For a compact comparison of one-action planning, batched planning, skill replay, and deterministic
semantic actions on the controlled fixtures, run:

```bash
JEV_LLM=ollama:qwen3.5:4b uv run python -m bench.compare --reps 3
```

The default set includes the adversarial redirect task and representative admin, messaging, and
multi-page shop workflows. The harness writes raw results under `results/`. These are controlled
fixture measurements; they do not establish broad public-web reliability.

Look at the test site yourself: `cd sites && python3 -m http.server 8765`, then open http://127.0.0.1:8765/chat.html
(also `signup`, `users`, `shop/index`, `settings`, `flights`, `news`, `wizard`).

### Use it from an MCP client

```bash
uv run python -m jev.serve_model qwen3.5-4b           # executor model on :8190 (keep running)
<your-mcp-client> add jev -- uv run --directory /path/to/jev python -m jev.mcp_server
```
Env vars: `JEV_HEADLESS=0` shows the browser, `JEV_GUARD=allow` disables the confirmation guard, and
`JEV_LLM=llamacpp:<url>` or `ollama:<model>` picks the backend.

## Known limitations

- The test website is controlled and small (9 apps plus a deliberate adversarial fixture; 13 benchmark scenarios). Real sites add iframes, shadow-DOM-heavy UIs,
  canvas apps, anti-bot measures and login walls. The observer handles open shadow roots and frames, but it has
  not been evaluated on real sites.
- Visual fallback for canvas or unlabeled controls is not implemented. The cockpit shows screenshots
  as evidence but does not use vision to locate or operate controls.
- Skill-cache keys use quoted literals in the task (`"Bob Kumar"`); tasks phrased without quotes still work but
  don't generalize across parameter values.
- The plan audit only knows about quoted values; unquoted requirements ("on the Pro plan") rely on the model.
