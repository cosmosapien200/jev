# Prior art

Projects and research close to this engine, what each does, and how this project differs. Details
marked *(checked)* were read from the project's own repository or model card on 2026-12-12; the rest
are summaries from general knowledge of the field and should be checked against the source before
being quoted in a pitch or paper.

## Summary

The input/output format is **not new**: a numbered list of page elements in (`[e12] button "Send"`)
and a JSON action out (`{"op": "click", "id": "e12"}`) is the convention of browser-agent research
since WebArena, and of tools like Playwright MCP. We follow it deliberately, so the engine is
compatible with existing datasets and models.

What this project adds is around that format:

1. **Fully local executor.** A 4B model on a consumer GPU (RTX 3060), no API keys, no page content
   leaves the machine, $0 per run.
2. **Batched plans.** One model call returns every action possible on the current page, not one
   action per call (≈2.3 calls per task on our test site).
3. **A per-page typed grammar.** The JSON schema is generated for each page: ids are an enum of the
   elements present, `fill` can only target text fields, `select` only dropdowns. An invalid or
   invented target cannot be produced.
4. **Code checks before commit.** A deterministic audit holds back save/submit/send until every
   value in the task is entered and no unmentioned setting is flipped; an irreversible-action guard
   pauses delete/pay/send for confirmation.
5. **Never act on a guess.** Ambiguous targets are reported with candidates; ids from an old page
   are never clicked; replays need the exact name ("Omar Wu" never becomes "Dan Wu").
6. **Skill cache with zero-inference replay.** A successful run is stored as a parameterised path,
   keyed to the page and screen; the next run with new values replays it with no model call
   (≈0.8 s), and falls back to the model when anything fails.
7. **Training data from its own runs.** Every successful step is logged in chat format for
   fine-tuning a smaller executor.

## Comparable tools

### fastbrowse (Agent Labs) *(checked)*
https://github.com/agent-labs-dev/fastbrowse

A full browser-agent product: CLI, Python/Node/Go SDKs, a Chrome extension, a desktop app, a cloud
API and an MCP server (`browse` tool). A cloud LLM (OpenRouter by default; local models possible)
picks actions from the page's indexed controls each step; TypeSafe's **Jev** choice model answers
the safety questions code gates on (is this click irreversible, did the task ask for it). Answers
cite verbatim quotes from the page. Secrets are passed by name and typed only on their declared
origin; step, time and dollar limits are enforced in code; server flags cap what a calling model may
do. Rust core. Published: 89.9% on 53 live tasks at ≈$0.015 per run.

**Different here:** fastbrowse calls a model every step and pays per run; this engine plans a batch
per page with a local model and replays learned paths with no model at all. fastbrowse is far more
mature on product surface, sign-in, secrets and citations; those are ideas to adopt (see below).

### jev-browser (Ying-Kai Liao) *(checked)*
https://github.com/ying-kai-liao/jev-browser

An MCP server (and Claude Code plugin) where the calling LLM gives one goal at a time with any text
to type in `values`, and TypeSafe's **Jev** API (~300 ms) decides each round: which element, which
action, which value, and whether the step is done, blocked, an error or irreversible. Jev only
answers with probabilities (yes/no, pick one, score) and never writes text. Rich statuses
(`done`, `likely_done`, `needs_login`, `needs_confirmation`, `ambiguous`, `stuck`, `blocked`),
`browser_read` for question-focused reading, WebMCP support. Published: 40/42 live tasks, 0 false
"done" claims.

**Different here:** jev-browser depends on a hosted model per round; this engine runs offline, plans
several actions per call, and remembers paths. Its focus on honest statuses (0 false "done") and its
status vocabulary are worth adopting.

**Name clash:** "Jev" is TypeSafe's model name, and fastbrowse's benchmark lists a "Jev Ultrafast"
agent. This project's working name "JEV" should change before it is presented.

### Qwen3.5-0.8B browser-agent LoRA (xprilion) *(not yet read)*
https://huggingface.co/xprilion/Qwen3.5-0.8b-browser-agent-lora

A LoRA fine-tune of Qwen3.5-0.8B as a browser agent. Not consulted while building this engine; its
training data and output format have not been compared yet.

**Different here (to verify):** this project is the engine around a model (observer, grammar,
audit, guard, cache, MCP contract) rather than a model; a fine-tuned small model is a planned
component, trained on the engine's own logged runs.

### Playwright MCP (Microsoft)
The standard browser MCP server: tools for navigate/click/type, and an accessibility-tree snapshot
whose elements carry refs (`ref=e12`). The calling model reads the snapshot and issues every action
itself.

**Different here:** the big model does not read pages or issue each click; one call hands a task to
the local executor. Our element ids follow the same `e<n>` style.

### browser-use
Popular open-source agent library (plus a hosted service and "Ultrafast" model). Indexes interactive
elements with numbers, combines the DOM with screenshots, and lets an LLM choose actions per step.

**Different here:** per-step LLM calls versus a local batched executor with replay.

### Agent-E, SeeAct, Stagehand and similar
Research and developer agents that pair a DOM or screenshot view with a strong cloud model choosing
actions; Stagehand offers `act`/`extract`/`observe` primitives with caching of resolved actions.

**Different here:** cloud model per decision; our caching stores whole parameterised task paths with
a screen check, not single resolved selectors.

## Research foundations

| work | what it established | relation to this project |
|---|---|---|
| **MiniWoB++** (Shi et al. 2017; Liu et al. 2018) | ~100 small synthetic web tasks with built-in rewards | we run it as a public benchmark (`bench/miniwob.py`) |
| **WebShop** (2022) | simulated shopping with natural-language goals | — |
| **Mind2Web** (2023) | large dataset of real-site tasks; element-candidate ranking then action | same "pick an element, then an action" split |
| **WebArena / VisualWebArena** (2023–24) | self-hosted realistic sites; numbered accessibility-tree observations like `[1234] link 'Home'` | our page format follows this convention |
| **BrowserGym** (ServiceNow, 2024) | one interface over MiniWoB, WebArena, WorkArena and others | our MiniWoB harness copies its episode protocol |
| **WorkArena** (2024) | enterprise (ServiceNow) tasks | candidate benchmark |
| **Agent Workflow Memory** (2024), **Synapse** (2023) | reuse past successful trajectories as workflows or exemplars | closest research to our skill cache; ours replays without any model call and checks the screen first |
| **Constrained decoding** (llama.cpp GBNF, Outlines, XGrammar) | force model output to match a grammar | we generate the grammar per page, so it also limits ids and op-to-element types |
| **Distilling agents into small models** (e.g. WebLlama, AgentTrek-style trajectory data) | fine-tune small models on agent traces | our planned LoRA on the engine's own logged steps |

## Ideas to adopt from prior art

| idea | from | status here |
|---|---|---|
| Honest statuses: `likely_done`, `needs_login`, `ambiguous` (with candidates), `blocked` | jev-browser | partly (done / fail / needs_confirmation) |
| Report "false done" as a headline metric | jev-browser | measured in our logs, not yet published |
| Secrets by name, typed only on their origin, redacted everywhere | fastbrowse | missing |
| Server flags set the ceiling; a call may ask for less, never more | fastbrowse | missing |
| Answers cite verbatim page quotes | fastbrowse | missing (page text is now captured) |
| Question-focused reading (`browser_read`) | jev-browser | missing; our relevance filter could do it without a model |
| Use a page's own WebMCP tools when present | jev-browser | missing |
| Keep traces of failed runs, private, auto-deleted | fastbrowse | benchmark only; MCP server should too |
