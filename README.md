# WebErrand: a local second brain for web chores

**Your agent plans, WebErrand clicks.** A frontier model (Claude, GPT, Gemini…) hands a browser chore to WebErrand
in **one MCP tool call** instead of one call per click. WebErrand finishes it with the cheapest path that works: a
saved skill replayed with no AI at all, the big model's own semantic steps resolved deterministically, or a small
**Qwen3.5-4B running on a consumer GPU**. Every result is checked against the real page, not the model's word.

Built in 48 hours for **Agent Stack 48** (lablab.ai):
[submission page](https://lablab.build/ai-hackathons/agent-stack-48-ai-agents-hackathon/cosmosapiens/weberrandmcp-local-second-brain-for-web-chores)

> **Name note.** WebErrand (submitted as *WebErrandMCP*) was code-named **JEV** while we built it, so the Python
> package is `jev/`, the MCP tools are `jev_task`, `jev_act` and so on, and some pages still say JEV.

## Try it in 2 minutes

| | |
|---|---|
| **Demo website** | **https://cosmosapien200.github.io/jev-flight-deck/** — press **"Take the 2-minute tour"**: six real recorded runs, step by step |
| **Live, on our GPU** | When our PC is online, the demo website shows a green **"On air now · try it live"** button. It opens the real system: run the example chores or **type your own**, in three modes (WebErrand alone · Cloud AI + WebErrand · Cloud AI alone, for comparison) |
| **Demo cockpit code** | the [`demo` branch](https://github.com/cosmosapien200/jev/tree/demo/cockpit): FastAPI + React, drives this engine as an ordinary MCP client |

## Results

All numbers come from code (`bench/`), with ground-truth checks and full per-step traces. Details in
[RESULTS.md](RESULTS.md).

| Measure | Result |
|---|---|
| Test chores done by the local 4B model (batch planning) | **33/33** (one-action-per-call loop: 30/33) |
| Prompt tokens per chore, vs. the usual one-action-per-call loop | **1,490 vs 3,987 (−63%)** |
| Repeating a learned chore with new values (skill cache) | **33/33, 0.84 s median, 0.4 model calls per chore** |
| Big model sends semantic steps, WebErrand resolves them | **36/36, 0.80 s median** |
| What the calling big model spends on the 11 test chores (tool calls · tokens read) | **50 → 10 calls · 16,434 → 2,682 tokens** (with `jev_act`; 1,263 with `jev_task`) |
| MiniWoB++ (public benchmark), actionable tasks, 4B model | **55.9%** |

Hardware: one RTX 3060 (12 GB), llama.cpp, headless Chromium.

## How it works

```
 big model ──(1 call)──► jev_act  [semantic batch: button "Send" near "Bob"] ──► resolver ──► Playwright
           └─(1 call)──► jev_task "Send "hi" to "Bob""  ──► skill cache hit? ──► replay (0 inference)
                                                         └─► local model plans batches ──► executor
                                                                  ▲  compact snapshot (role/name/context)
                                                                  └── audit + deterministic verify
```

1. **Memory first:** a chore done before is replayed from the skill cache with the new values. No AI call.
2. **Big model's own steps:** semantic targets (`button "Send" near "Bob"`) are resolved deterministically.
3. **Local model last:** Qwen3.5-4B reads a compact page snapshot and plans a batch of actions. Grammar-constrained
   decoding makes invented element ids impossible.
4. **Checked, and safe:** success is checked on the page; a plan audit holds back submit clicks until every
   requested value is entered; send / delete / pay can wait for human approval.

A step-by-step walkthrough is in [ARCHITECTURE.md](ARCHITECTURE.md) (and as a PDF:
[docs/JEV_step_by_step.pdf](docs/JEV_step_by_step.pdf)). Per-step logs of every Qwen3.5-4B run (prompt in, JSON out,
what executed) are in [results/traces/qwen3.5-4b/INDEX.md](results/traces/qwen3.5-4b/INDEX.md).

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
| Authorization for sensitive operations | **Irreversible-action guard**: send / delete / pay steps are held and reported as `needs_confirmation` until the caller approves with `jev_confirm`; every step is audited | Safe default for an agent tool |
| — | **MCP server**: `jev_open / jev_observe / jev_find / jev_read / jev_act / jev_task / jev_confirm / jev_wait / jev_screenshot / jev_tabs`; every result is a report with STATUS, per-step outcome, evidence and the page state for the next step | Any MCP agent can use JEV directly, in few calls |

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
jev/mcp_server.py   MCP server: 10 tools, with model-facing instructions
jev/session.py      browser session for the MCP server: tabs, dialogs, popups, CDP attach, local-model health
jev/report.py       what tools send back: STATUS / STEPS / CHECK / FALLBACK / NEXT / EVIDENCE / PAGE
sites/              controlled test website (8 apps); bench/tasks.py: 10 scenarios with ground-truth checks
bench/run.py        benchmark harness; bench/sweep.sh: all models; bench/report.py: tables
tests/              unit, browser and MCP end-to-end tests
```

## Run it yourself

Full installation guide (llama.cpp, model download, troubleshooting): [INSTALL.md](INSTALL.md).
Short version: `./scripts/setup.sh`

```bash
cd jev
uv sync && uv run playwright install chromium
uv run pytest -q                                          # 50 tests: unit + browser + MCP e2e (no model needed)

# deterministic direct path, no model needed except for repairs
uv run python -m bench.run --configs macro -v

# local model: list the presets, then benchmark one (the harness starts and stops llama-server)
uv run python -m jev.serve_model --list
uv run python -m bench.run --preset qwen3.5-4b --configs step_full,batch,cache --reps 3 --trace results/traces/qwen3.5-4b -v
./bench/sweep.sh ministral3-3b qwen3.5-4b gemma4-e4b qwen3.5-9b qwen4-35b-a3b
uv run python -m bench.report results/sweep/*.json

# public benchmark: MiniWoB++ (needs a clone, see INSTALL.md step 6); full logs in results/miniwob/
uv run python -m bench.miniwob --preset qwen3.5-4b --seeds 3
```

Look at the test site yourself: `cd sites && python3 -m http.server 8765`, then open http://127.0.0.1:8765/chat.html
(also `signup`, `users`, `shop/index`, `settings`, `flights`, `news`, `wizard`).

### Use it from Claude Code (MCP)

```bash
uv run python -m jev.serve_model qwen3.5-4b           # executor model on :8190 (keep running)
claude mcp add jev -- uv run --directory /path/to/jev python -m jev.mcp_server
```
Env vars: `JEV_HEADLESS=0` shows the browser, `JEV_GUARD=allow` disables the guardrails, and
`JEV_LLM=llamacpp:<url>` or `ollama:<model>` picks the backend.

## Known limitations

- The test website is controlled and small (8 apps, 10 scenarios). Real sites add iframes, shadow-DOM-heavy UIs,
  canvas apps, anti-bot measures and login walls. The observer handles open shadow roots and frames, but it has
  not been evaluated on real sites.
- Vision fallback (screenshot plus a VLM for canvas or unlabeled UIs) is not implemented; Qwen3.5 and Gemma 4 have
  vision encoders, so this is the natural next step.
- Skill-cache keys use quoted literals in the task (`"Bob Kumar"`); tasks phrased without quotes still work but
  don't generalize across parameter values.
- The plan audit only knows about quoted values; unquoted requirements ("on the Pro plan") rely on the model.
