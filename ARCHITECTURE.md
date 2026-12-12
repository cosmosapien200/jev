# JEV architecture, step by step

This document follows a request through the engine from the moment a big model calls JEV until the
result comes back. Each step names the file and function that does it, so you can read the code next
to the text. Numbers such as "60 ms" are the defaults in the code.

```
 ┌────────────────────────── big model (Claude, etc.) ───────────────────────────┐
 │  1 call:  jev_act([...semantic actions...], expect)  or  jev_task(goal, expect)│
 └───────────────────────────────────────┬───────────────────────────────────────┘
                                         │ MCP (jev/mcp_server.py)
                                         ▼
 ┌──────────────────────────────── Engine (jev/engine.py) ────────────────────────┐
 │  run_actions: semantic batch ──► Executor ──(miss)──► local repair (1 call)     │
 │  run_task:    skill cache? ──yes──► replay (0 calls)                            │
 │                        └─no──► loop: observe ► plan (local model) ► audit ►     │
 │                                      execute batch ► wait/observe ► verify      │
 └───────┬──────────────────────┬──────────────────────┬──────────────────────────┘
         │                      │                      │
   Observer (snapshot.js,  Planner (planner.py)   Executor (executor.py)
   observer.py)            + LLM client (llm.py)  + Resolver (resolver.py)
         │                      │                      │
         └──────── Playwright / Chromium ──────────────┘   llama-server (GPU)
```

---

## Part 1: the building blocks

### Step 1. Observe the page: `jev/snapshot.js` (via `observer.observe`)

One `page.evaluate()` call runs `snapshot.js` inside the page and returns everything the engine needs.
It is the only way JEV "sees" a page (no screenshots).

1. **Walk the DOM**, including open shadow roots. Same-origin and cross-origin child frames are walked by
   `observer.observe`, which runs the same script in each frame and prefixes those ids with `f<n>`.
2. **Decide the role** of each element (`roleOf`): an explicit `role` attribute wins; otherwise from the tag
   (`a[href]` → link, `<select>` → combobox, `input[type=checkbox]` → checkbox, `contenteditable` → textbox,
   elements with `onclick`/`tabindex` → button). Only interactive roles are kept: button, link, textbox,
   searchbox, checkbox, radio, switch, tab, menuitem, option, combobox, slider, spinbutton, …
   **Clickable only through JavaScript** → role `clickable`: plain `<span>`/`<div>`/SVG shapes that get a
   click listener. An init script (`jev/hooks.js`, registered with `observer.instrument(context)` before the
   page loads) wraps `addEventListener` and marks every element that receives a click/mousedown/pointer
   listener; `onclick` properties count too, and so does the outermost element with a pointer cursor
   (catches handlers delegated to a parent). Not listed: a span inside a real control (the control is listed),
   an element that wraps real controls, and a parent that only delegates clicks to its pointer-cursor children.
3. **Drop what a user could not interact with** (`isVisible` + occlusion check):
   zero size, `display:none`, `visibility:hidden`, `aria-hidden`, `hidden`, `inert`, a transparent
   (`opacity:0`) ancestor; a transparent control itself is kept if it is a checkbox/radio or the element that
   receives clicks at its position (the common custom-checkbox pattern); and,
   for elements inside the viewport, anything whose centre is covered by another element
   (`document.elementFromPoint`). That is how the table rows *behind* a modal disappear from the snapshot
   while the modal is open.
4. **Compute the accessible name** (`nameOf`): `aria-label` → `aria-labelledby` → `<label for>` → wrapping
   `<label>` → placeholder → button value → title → `name` attribute → inner text → image alt. An element
   with no text at all (an icon, a coloured box, an SVG shape) is described by tag, class, colour and id,
   e.g. `span .star color rgb(255, 215, 0)` or `circle color red #dot`.
5. **Compute disambiguating context** (`contextOf`). This is what tells two identical "Delete" buttons apart:
   - in a table row: `row: Carol Diaz | carol@acme.io` (other cell texts in the row)
   - in a list item / article / card: `in: <its heading>`
   - inside a dialog: `dialog: Delete Carol Diaz?`; inside a fieldset: `group: Plan`; inside a menu: `menu: …`
   - an icon with no text: `in: <text of the nearest ancestor that has text>`, so the star of the email
     from Deva says `in: Deva Morbi. Purus…`
6. **Read the state** (`stateOf`): disabled, checked, expanded, selected, current value, `<select>` options,
   input type.
7. **Give each element a stable id**: the first time an element is seen it gets an attribute
   `data-jev-id="e17"` from a counter on `window`. The same DOM node keeps its id in every later snapshot,
   and new nodes get new numbers, so ids stay valid when a dropdown opens or a list re-renders.
8. **Tag the document**: `window.__jevDoc` is a random token created once per document. A new page gets a
   new token, and the executor uses it to know whether an id still belongs to the page it was issued on.
9. **Collect page text signals**: up to 30 headings, alerts and status messages (e.g. a toast "Settings saved").
10. **Collect visible page text** (`content`): the text a task may need to *read* but cannot click, one entry per
   block; table rows come out as `Language | Bengali`. Left out: hidden text, headings (already listed), text
   inside listed elements, label text (already the control's name).

Cost: one round trip, about 5–20 ms on the test pages (about 600 elements on the news page).

### Step 2. Compress it for a model: `observer.render`

The snapshot becomes compact text, one line per element:

```
PAGE "Admin · Users" http://127.0.0.1:8765/users.html
# Users
[e12] button "Edit" <row: Carol Diaz | carol@acme.io>
[e13] button "Delete" <row: Carol Diaz | carol@acme.io>
[e14] combobox "Role" (value="Editor", options=Admin|Editor|Viewer) <row: Dan Wu | dan@acme.io>
```

- With a task, **relevance filtering** keeps the 60 most relevant elements (`relevance()`): word overlap
  between the task and the element's name, context and options (×3), prefix matches (+1), a bonus for inputs
  (+1.5) and for submit-like buttons (+1), a small penalty for off-screen elements. The rest are summarised
  as `... N less relevant elements omitted`. Document order is preserved.
- **Page text** goes under `TEXT:` before the elements. Text that only repeats an element's name or context,
  and a block that repeats the task, are dropped. If it doesn't fit 1,200 characters / 20 blocks, the blocks
  sharing most words with the task are kept.
- `render_json_full` is the uncompressed form (every field as JSON). Only the *conventional baseline* uses it.
- `diff(before, after)` compares two snapshots by semantic key (role, name, context): added, removed,
  changed elements, new texts, URL change. It goes into the `jev_act` result so the caller does not have to
  re-read the page.

On the news page, the whole model prompt with the compact rendering is about 2,100 tokens; with the full
JSON it is 37,844 tokens, which overflowed the model's 32K context in every conventional run.

### Step 3. Resolve a semantic target: `jev/resolver.py`

A big model does not need element ids. It can write `'button "Delete" near "Carol Diaz"'`.

1. **Parse** (`Target.parse`): optional role, quoted name, optional `near "…"`. Role synonyms are normalised
   (`input`/`field` → textbox, `dropdown`/`select` → combobox, …). A dict `{"role","name","near"}` also works.
2. **Score every element** (`_score`):

   | signal | points |
   |---|---|
   | name equals target name | +10 |
   | name starts with it / it starts with name | +7 |
   | name contains it | +6 |
   | word overlap | up to +4 |
   | target is one of a `<select>`'s options | +3 |
   | same role / related role / wrong role | +3 / +1 / −4 |
   | `near` text found in the context / partial word overlap / absent | +5 / up to +4 / −3 |
   | disabled / off-screen | −1 / −0.2 |

3. **Decide**: the best element must score at least 5 **and** beat the runner-up by at least 1.5.
   Otherwise the result is "ambiguous" (with the candidates listed) or "no match". The engine never
   guesses between look-alikes.
4. `resolve_key` is the replay variant: an exact (role, name, context) match first, then the scored match.

### Step 4. Execute actions: `jev/executor.py`

`Executor.run(actions, snapshot)` runs a list of actions in order. Each action is
`{"op", "id" | "target" | "key", "value"}`. For each action:

1. **Validate the op** (`click fill type press select check uncheck hover scroll navigate wait wait_for`).
2. **Find the element** (`_find`):
   - If an earlier action in this batch changed the page, semantic targets are resolved against a **fresh**
     snapshot ("dirty" flag). Ids stay valid; names and positions might not.
   - `id`: check the document token first. If the page navigated, stop the batch with `page_changed` rather
     than click whatever now carries that id. If the node was re-rendered on the same page, re-find it by its
     semantic key (self-healing).
   - `target`: resolve (Step 3). If it is not there yet, poll for up to 1.5 s, which covers elements that
     appear after an animation or a fetch.
   - `key` (skill replay): exact semantic key, also polled.
3. **Check id/value consistency** (`value_names_other_toggle`): a model that wrote `check radio
   "Enterprise"` with value `"Pro"` gets the "Pro" radio. The explicit name is the stronger signal.
4. **Irreversible-action guard**: clicking something named send, delete, pay, purchase, transfer, … is
   blocked when the guard is on, and the run returns `needs_confirmation` with the remaining actions.
5. **Normalise the op** (`canonicalize`), turning obvious slips into the op that was meant:
   - `click checkbox` with value "checked" → `check` (idempotent: repeating it cannot untick the box)
   - `click` / `press` with a value on a text field → `fill` (press "2" into "1" would make "12")
   - `fill` / `click` with a value on a dropdown → `select`; `select` on a radio → `check`
   - `check` on a dropdown with a value → `select`; on anything else → `click`
   - `select` on something that is not a dropdown (e.g. a link) → **error without clicking it**
6. **Perform it** through Playwright (`_do`), which waits for the element to be actionable:
   - `select` on a native `<select>`: the option is matched against the snapshot first (exact, then unique
     partial match, so "Tokyo" finds "Tokyo Haneda (HND)") and selected directly.
   - `select` on a custom ARIA dropdown (`_custom_select`): open it (or type into it, if it is an
     autocomplete input), wait for options, resolve the wanted option among them, click it. One action
     replaces "click, look, click".
7. **Settle** (`settle`) before the next action, without fixed sleeps:
   1. wait 30 ms so a navigation started by the click can begin;
   2. if a main-frame navigation request is in flight (tracked by a Playwright `request` listener), wait for
      the new document's `DOMContentLoaded`;
   3. wait until DOM mutations have been quiet for 60 ms (a `MutationObserver` in the page, 1.5 s cap);
   4. while a loading indicator is visible (`aria-busy`, `role=progressbar`, short text "Loading…",
      "Please wait", "Searching"), keep waiting, up to 4 s.
8. **Record** a `StepResult`: the action, success, time, resolved id, semantic key, risk flag and the op
   actually executed.

The batch stops at the first error, at a page change (for id-based actions), or at the guard.
`check_expect(page, expect)` then checks the postcondition without a model: `text` must appear,
`not_text` must not, `url` must contain a substring.

### Step 5. Ask the local model for a plan: `jev/planner.py` + `jev/llm.py`

1. **Prompt.** The system prompt (fixed, see `SYSTEM_BATCH`) explains the line format and the ops, and sets
   the rules: emit *every* action you can already do; if an action reveals new elements (menu, dialog, tab,
   new page), make it the last one and set `status: "continue"`; use the `<context>` to choose between
   duplicates; enter every value from the task.
   The user message is:
   ```
   TASK: <goal>
   HISTORY: <what ran so far, e.g. click e4 (button "Bob Kumar"): ok>
   <notes from the engine, e.g. values not entered yet>
   PAGE: <compact rendering from Step 2>
   JSON plan:
   ```
2. **Typed output grammar** (`plan_schema`). The JSON schema is built *for this page*:
   `{"actions":[{"op","id","value"}...], "status": continue|done|fail, "success_text"}`, where each action
   is one of these shapes:
   - `click`/`hover` → any element id
   - `press`/`scroll` → any id or none
   - `fill` → only text fields
   - `select` → only dropdowns
   - `check`/`uncheck` → only toggles

   A shape is left out when the page has no matching element. llama.cpp compiles the schema into a grammar
   (GBNF) and constrains decoding with it, so the model **cannot** produce invalid JSON, an id that is not on
   the page, or `fill` on a button. `navigate`, `wait` and `type` are not offered to the local model at all
   (small models invent URLs, add needless sleeps, and append text to fields that already have a value).
3. **Call** (`LlamaCpp.chat_json`): OpenAI-compatible `/v1/chat/completions` on `llama-server` with
   `response_format: json_schema`, temperature 0, seed 0, thinking disabled, `cache_prompt: true`. The
   system prompt and the start of the user message are identical across steps, so llama.cpp reuses its KV
   cache for that prefix.
4. Every call records prompt and output tokens, timings, cached tokens, and the exact prompt and raw output
   (for the traces).

### Step 6. The skill cache: `jev/skills.py`

- **Key** = page + task template. The page is host + normalised path + hash route (`/app/#/users` and
  `/app/#/settings` are different pages; `/` and `/index.html` are the same; the query string is ignored).
  Quoted values in the task become slots: `Send "hi" to "Bob Kumar"` → `send {0} to {1}`.
- **Screen check.** One URL can show different screens (a single-page app, tabs). Each path also stores
  the title and headings of the screen it was learned on, and is only replayed on a screen that matches
  (same title, at least half the headings shared; a popup adding a heading still matches). The same words
  on another screen go to the model, which learns a separate path for that screen.
- **Stored steps** keep each element's semantic key (role, name, context) and value, with slots substituted.
  A context that mentions a parameter is reduced to that parameter (`row: {0} | dan@acme.io` → `{0}`), so the
  old row's details don't leak into the replay.
- **Several paths per task** (up to 3), most recently successful first. Example: "click the contact" (when
  listed) and "search, then click the contact" (when not).
- **Failures always fall back to the model.** A replay that can't find a step, whose result the expectation
  check doesn't see, or that crashes, hands over to the local model (keeping any steps it did). The failed
  path moves behind the others; after 2 failures in a row it is deleted; a success resets the count. With
  no model configured the task fails cleanly instead. A corrupt cache file is ignored, and writes are atomic.
- **Lookup** fills the slots with the new values: `Send "yo" to "Ann Lee"` replays with
  `("button", "Ann Lee", "")` and value `"yo"`.
- **Replay never guesses**: a remembered step must find an element with exactly the remembered name (only the
  context may differ). "Omar Wu" never falls back to "Dan Wu".
- **Optional popup steps**: a remembered plain click inside a dialog ("Got it" on a one-time tip) is skipped
  when that dialog isn't there. Never for the last step or for delete/send/confirm-type buttons.
- **Cleaning before saving**: only the final attempt is kept, repeats are removed, and a value first typed
  into the wrong field (a message typed into the search box) is dropped.

---

## Part 2: what happens on a call

### Path A: `jev_act`, the big model sends the whole batch (`Engine.run_actions`)

```
jev_act([click 'button "Bob Kumar"', fill 'textbox "Write a message"' = "hi", click 'button "Send message"'],
        expect={"text": "You: hi"})
```

1. Take a snapshot (the "before" state for the diff).
2. Run the batch through the executor (Step 4). Semantic targets are resolved deterministically:
   **no model call**.
3. If a step fails (no match, ambiguous, timeout), **repair just that step**: ask the local model one
   question in one-action mode ("perform exactly this step: click button "Remove user" near "Eve Moss";
   the previous attempt failed: …") against a fresh snapshot, then continue with the rest of the batch.
   Up to 3 repairs. The big model is not involved.
4. If the guard blocked an irreversible action, return `needs_confirmation` with the remaining actions;
   `jev_confirm` runs exactly those, so earlier steps are not repeated.
5. Check `expect` (Step 4); attach the diff; return.

Measured on the test site: 30/30 success, median 0.85 s per task, 0.2 model calls per task (only the
deliberately mislabelled scenario needed repairs).

### Path B: `jev_task`, the big model delegates a goal (`Engine.run_task`)

```
jev_task('Change the role of "Dan Wu" to "Admin"', expect={"text": "Role updated"})
```

1. **Skill cache.** Try each remembered path (Step 6) in order. If one succeeds and `expect` holds, return
   `done`: **zero model calls**. A path that fails *before doing anything* left the page untouched, so the
   next path is tried. A path that fails *partway* has changed the page: its done steps are kept, the model is
   told "(already done, by replaying a remembered path: …)", and when the task succeeds the saved path is
   those steps plus the model's, so it is complete.
2. **Observe** the page (Step 1).
3. **Loop**, up to `max_steps` (8):
   1. **Plan** (Step 5): one model call returns a batch. Before the call, code adds a **search hint** when a
      quoted task value that looks like a name (Capitalised Words) appears nowhere on the page and the page has a
      search box: "not on this page: "Priya Nair" … type it into [e3] searchbox "Search contacts" first". Without
      it the 4B model clicked a visible look-alike contact instead of searching.
   2. **Audit the plan** (deterministic, before anything runs):
      - Find the first *commit* click in the plan (save, submit, send, create, confirm, apply, add to cart,
        place order, book, pay, finish, done, update, register, sign up, search).
      - Compute `missing_values`: quoted task values that no executed or planned action actually enters. A
        value counts only on fill/select (after normalisation, so `check combobox "Quantity" "2"` counts but
        `click link "Cart" "2"` does not), or as the name/context of a clicked element.
      - If something is missing and the plan has a commit: run only the actions **before** the commit, then
        look again. Hold the commit back and re-plan, with a note naming the missing values, if (a) those
        actions revealed new controls (e.g. a tab), (b) a missing value is an option or label visible now
        (e.g. Quantity offers "2"), or (c) an untouched text field could still take it. Otherwise the value
        belongs to a later page, so commit. At most 2 audits per task.
      - **Switch instructions count too** (`missing_toggles`): "turn off email notifications" is a to-do while
        the "Email notifications" switch is on and nothing in the plan touches it.
      - **Settings nobody asked to change** (`unrequested_toggles`): when the task names the switches to change,
        a planned click on another switch is dropped (and logged) before anything runs.
      - If nothing is committed but the plan claims `done` with values missing, run it and re-plan.
   3. **Execute** the batch (Step 4). If the page changed under it (new document), the rest of the batch is
      dropped and the history says "page changed; re-plan from the new page".
   4. **Observe once** for both verification and the next plan. If the last batch succeeded but the page
      looks identical, poll for up to 1.5 s (a UI that renders after a timer or fetch). Text that only
      disappeared (a placeholder removed while the next view renders) does not count as a change. If it still hasn't
      changed, add "those actions had NO visible effect; do not repeat them" to the history.
   5. **Verify**: if the model said `done`, or the caller gave `expect`, check the expectation (or the model's
      own `success_text`). On success, finish. If the model claimed done but the check failed, tell it so in
      the next prompt.
   6. On an execution error, add "last action failed; choose a different element or approach".
4. **Learn.** On success, store a skill (Step 6) from the executed steps: first the trimmed final attempt
   (everything before the last restart is dropped); if trimming lost a task value, the whole run with
   consecutive duplicates removed; **never** a run that left a task value unused, since it may be "done" but
   wrong.

What the trace of a typical run looks like (`results/traces/qwen3.5-4b/chat_send__batch__rep0.md`):

```
Step 1  model sees the contact list          → plans [click e4 (Bob Kumar)], status continue
        engine clicks, settles, waits for the chat pane (rendered after 250 ms)
Step 2  model sees the new textbox and button → plans [fill e7 "Running 10 minutes late", press e8 Enter], status done
        audit: every quoted value is used → run; expect "You: Running 10 minutes late" holds → done
        skill stored: send {0} to {1}
```

### Path C: `jev_observe` / `jev_open`

Return the compact rendering (Step 2), optionally filtered by a focus string. The big model uses it only
when it doesn't know the page well enough to write semantic targets.

---

## Part 3: around the engine

| file | role |
|---|---|
| `jev/mcp_server.py` | MCP tools `jev_open`, `jev_observe`, `jev_act`, `jev_task`, `jev_confirm`. Owns one browser page, one engine, the skill cache file (`~/.cache/jev_skills.json`) and the pending guarded action. |
| `jev/serve_model.py` | Starts `llama-server` with a tuned preset per model (all layers on GPU for dense models; experts on CPU with a GPU expert cache for the 35B MoE). |
| `jev/llm.py` | llama.cpp and Ollama clients with the same interface. |
| `sites/` | The controlled test website: chat, signup form, admin table with a confirm modal, 4-page shop, tabbed settings with switches, flight search with an async custom dropdown, a 300-link news page, a 3-step wizard, a messenger where only 4 contacts are listed and the rest must be searched (`?tip=1` adds a one-time popup). Each app records what happened in `localStorage`; that is the ground truth. |
| `bench/tasks.py` | The test cases: start page, task text, expectation, ground-truth check, and the semantic batch a big model would send. **This is the only hand-written part of the benchmark.** |
| `bench/run.py` | Runs the configurations, checks ground truth, writes results JSON and (with `--trace`) one generated markdown log per run plus `INDEX.md` and `trace.jsonl`. |
| `bench/report.py` | Turns results JSON into the tables in `RESULTS.md`. |
| `tests/` | 50 tests: resolver, skills, audit, normalisation, typed grammar (unit); stale ids, occlusion, loading waits, custom dropdowns, idempotent checks, the guard (browser); the full MCP protocol (end to end); remembered paths on the messenger site with a scripted stand-in model (`test_skill_paths.py`); which page a path belongs to and every replay-failure fallback on `sites/portal.html` (`test_skill_cache.py`). |

## Design rules that run through all of it

1. **Deterministic first, model last.** Anything code can decide (finding an element by name, waiting for a
   page, verifying a result, catching a forgotten value) is decided by code. The model is used for judgement
   only, and as rarely as possible.
2. **Make wrong output impossible rather than detecting it later.** Typed grammar with per-page id enums;
   ids bound to a document; ops the model can't misuse are not offered.
3. **Never act on a guess.** Ambiguous targets are reported, not picked. Ids from an old page are not
   clicked. `select` on a non-dropdown fails without clicking.
4. **Check before the irreversible step.** The plan audit and the guard both sit before the commit click.
5. **One call per task for the big model.** Its turns are the expensive resource; everything else happens
   inside that one call.
