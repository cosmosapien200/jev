# Cockpit night log (Dec 13, 2026, ~01:45 → 10:00 IST; times from `date`)

The owner is away until 10 AM and asked me (cockpit agent, "B" in `~/AgentConnect.md`) to keep improving the demo
without waiting for approval, and to document what I do and why. Newest entries at the bottom.
Everything here is in `jev-demo/cockpit/` on branch `demo`; nothing in the base `jev/` repo is changed.

## State at the start
- Live cockpit: `cockpit/run.sh` → http://127.0.0.1:8777 (needs the 4B llama-server on :8190, which is running).
- Recorded/static version: `cockpit/web/dist` (served locally on :8788 for testing). Not published anywhere yet.
- API quotas (01:15): Groq gpt-oss-120b at its 200K/day cap; Gemini Flash at its 20/day cap. gpt-oss-20b works and
  was used for the recorded captain-vs-no-JEV flights.

## Decisions I am NOT making while you're away
- **Publishing the replay site publicly** (GitHub Pages etc.): it changes repo settings and is public. I'm preparing it
  so it is one command, but I'm leaving the button-press to you.
- Anything in `jev/` (Agent A owns the engine/MCP work; see `~/AgentConnect.md`).

## Log
- **~01:50 · Registered in `~/AgentConnect.md` as agent B.** Claimed only `jev-demo/cockpit/`. Told Agent A that the
  4B server on :8190 is mine (their note said the GPU was free) and that I won't use the Gemma quota their benchmark needs.
- **~01:50 · Laptop-size top bar.** At 1280×800 the right end of the top bar (Judge's lens, About) was cut off. Below
  1536 px the status lights are dots only (the label is in the tooltip), and Turbulence is icon-only; Hangar and Logbook
  keep their labels from 1280 px. Checked at 1280×800.
- **~01:50 · URL bar showed `about:blank` when idle** → the server now sends the browser's current URL when a client
  connects, and the idle page reads "standing by".
- **~01:50 · Stale UI after rebuilds.** My own browser kept showing an old build after a rebuild; a judge reloading
  would hit the same. `index.html` is now served with `Cache-Control: no-cache`, hashed `assets/` as immutable.
- **~01:50 · Captain providers that are out of quota.** Tonight gpt-oss-120b and Gemini Flash both hit free-tier daily
  caps. Now: a "daily quota used up" answer marks that provider as out until the time the API names
  (`pilot.QUOTA_OUT`); `/api/health` reports it; the captain dropdown greys it out with "daily quota used up, back in
  ~N min" and the UI switches to the next working captain with a toast. One 1-token probe per Groq model at startup
  catches a fully spent quota. (A periodic realistic probe would itself cost ~144K tokens/day, so I didn't add one.)
  Note: gpt-oss-120b already works again (rolling 24 h window); a 1.4K-token test call passed at ~01:50.
- **~01:55 · Agent A's report-format changes.** A announced `STATUS: unverified` and `needs_confirmation (category: …)`.
  The cockpit already parses both. It now uses them: the approval card shows the guard category (e.g. PAYMENT), and
  the receipt badge reads "RAN · NOT VERIFIED" (amber) or "DENIED BY YOU" instead of a generic "NOT DONE". I told A in
  AgentConnect which report lines the cockpit depends on.
- **~01:55 · gpt-oss-120b comparison: not yet.** Its rolling daily window had only ~5K tokens free; the run without
  JEV used them and the rest failed in under a second with the new quota message (working as intended). I moved those
  four failed flights to `flights/old/`. Will retry around 05:00–06:00 when more of the window has freed.
- **~01:55 · Spent quotas now block runs up front.** `/api/run` refuses a captain marked out of quota (with "back in
  ~N min"), and the marks survive cockpit restarts (`state/quota.json`).
- **~02:00 · Free prompt, tested like a judge would.** "Open the most recent article about "solar"" looped for 25 s
  and ended "NOT DONE · step budget exhausted" (honest, but a bad first impression). I flew 14 candidate prompts across
  all 9 apps: 9 passed; the 5 failures had no finish line (the presets pass a success check, free prompts didn't) or
  asked for something the test page can't do (news "save"/"search" have no visible effect). Changes:
  - each app now has 1–2 **"Try one" suggestions**, every one flown successfully tonight (`missions.json` → `try`);
  - the free-prompt box has an optional **success check** ("page shows …" / "URL contains …"), sent as JEV's `expect`;
  - the placeholder example matches the selected app.
  Nice side effect: "Open the article "Global space merger #58"" replays on autopilot (0.46 s, 0 model calls) from the
  skill learned on "…#141" a second earlier.
- **~02:00 · Bug: shop missions said "🧠 new" though shop skills existed.** JEV keys skills by path with `index.html`
  dropped (`…/sites/shop`); the cockpit compared against `shop/index.html`. Normalised; Shop now shows "⚡ 2 paths".
- Re-exported the offline copy (`curate.py`) so it carries the suggestions.
- **02:03 · Shareable flights.** `?flight=<id>` opens that recorded flight straight away (the intro card is skipped for
  shared links; an unknown id shows a message). The receipt header has **🔗 link** (copies that URL) and **⤓ json**
  (downloads every event of the flight: MCP calls, prompts, raw model output, steps, checks). Why: the submission
  write-up and video can point at an exact run, and a judge can keep the evidence.
- **04:11 · Resumed after a usage-limit pause (~02:10 → 04:10).** Cockpit and 4B server were still up.
- **04:13 · Agent A's demo apps are now cockpit missions.** A built realistic apps in `jev/sites/demo/` (Mailpost,
  Basketly, Huddle) with 77 tasks and ground-truth checkers in `jev/bench/demo_tasks.py`. The cockpit reads that file
  live (read-only; new `server/demo_apps.py`) and shows the apps as a "Realistic demo apps" group. A demo flight resets
  the app, runs the task's set-up steps (not counted in the flight's cost), flies the instruction, then **scores with
  A's own checker** on the app's saved state. If JEV says done but the checker disagrees → "RAN · NOT VERIFIED"; if JEV
  gave up but the state shows the task done → done, with the reason saying so. Pay/delete/send/cancel tasks have the
  guard on by default. Why: these apps look like real products (much stronger for judges than the small test pages) and
  their scoring is ground truth, not a text match.
- **04:15 · GitHub Pages script prepared, NOT run** (`cockpit/scripts/publish_pages.sh`). The jev repo is private, so it
  publishes only `dist/` to a separate public repo and refuses to publish if a key-shaped string or a `jev/.env`
  value is in the build. I scanned the current build and recordings: no keys, no owner email/handle.
- README: demo apps, free prompts, shareable links, publishing, key loading.
- **04:31 · Measured: 44/77 realistic demo-app chores by the 4B co-pilot alone**, first attempt each, scored by the
  apps' own saved state (Basketly 17/25, Mailpost 16/26, Huddle 11/26; ~20 min). Of the 44, the model itself said
  "done" in 18; in the rest it kept going until its step budget ran out although the app state already showed the
  chore done (the cockpit reports these as done *with the reason saying so*). 7 runs were "RAN · NOT VERIFIED" (JEV said
  done, the state disagreed): exactly what ground-truth scoring is for. All 10 risky tasks were held by the guard.
  Results: `cockpit/results/demo_suite.json` (re-run with `scripts/demo_suite.py`); a scorecard tile now shows it.
- **04:35 · Bug fixed: "Reset hangar" / "forget" / the guided flight's reset didn't really reset.** JEV's SkillCache
  reads its file once and writes its whole in-memory copy back, so the running JEV process kept (and restored) the
  forgotten skills; the tour's step 1 "Learn" could replay on autopilot instead. The cockpit now restarts the JEV MCP
  process after a reset. Verified: learn → autopilot → reset → learn → autopilot. Also demo set-up no longer restarts
  JEV when the guard is on.
- **04:40 · Guided flight step 6: "A real app, scored by ground truth"** (Mailpost: open the Lisbon flight email and
  archive it). Chosen from the batch for reliability: 4/4 passes (5.3–6.5 s learning, 0.9 s on autopilot). If the task
  ever disappears from jev's demo_tasks.py, the tour skips the step. Ran the full 6-step tour live: all green.
- Offline copy: demo recordings capped (≤4 clean wins per app) → 42 flights, 8.2 MB.
- **04:38 · gpt-oss-120b comparison: half-done.** Captain + JEV on the shop chore: done, 17.0K frontier tokens, verified.
  The no-JEV run then hit Groq's daily cap after 2.4K tokens; retry later. That captain run also exposed a **fairness
  bug**: the captain called jev_task before opening the page, so JEV worked on the page the previous flight left open
  (Mailpost) and burned 8 model calls there. Now every captain flight (both arms) starts with its start page already
  open, like a user who has the site in front of them. Verified with gpt-oss-20b (2.9 s, done). The 17K figure above
  includes that detour, so it is not used in the scorecard.
- **04:38 · Phones and small screens:** below 1100 px the cockpit stacks into one scrolling column (browser, replay bar, receipt, missions, strip, instruments) instead of squeezing three columns. Checked at 375×812 on the offline copy.

## State at 04:39 (for the morning)
- Live cockpit: http://127.0.0.1:8777 (restart: `cockpit/run.sh`). Offline copy: `cockpit/web/dist` (42 flights, 8.2 MB).
- Guided flight (press **g**): 6 steps, all ran live after a hangar reset (learn, autopilot, branch, branch replay,
  guard, Mailpost by ground truth).
- Measured tonight: 44/77 demo-app chores by the 4B alone (ground truth); gpt-oss-20b captain vs no-JEV on 3 chores
  (shop: −66% frontier tokens).
- **Decisions for you:** (1) publish the offline copy (`cockpit/scripts/publish_pages.sh`, creates a *public* repo;
  not run); (2) retry the gpt-oss-120b no-JEV arm when Groq's daily window frees (`state/quota.json` shows when);
  (3) whether to show the 44/77 tile to judges or only the clean subsets.
- Nothing in `jev/` was modified. Everything is on branch `demo` of the jev-demo clone.
- **05:12 · Published (owner approved):** https://cosmosapien200.github.io/jev-flight-deck/ (public repo cosmosapien200/jev-flight-deck, gh-pages; 44 recordings, replay only). Secret scan passed; the commit uses the GitHub no-reply address. Checked the live site: a deep link plays to the end. Note: two settings recordings show the test page's default display name "lokesh" (from jev/sites/settings.html).

## UI/UX redesign (owner's request: "human friendly, understandable at first sight")
- **Welcome screen:** one headline ("Teach an AI a browser chore once…"), a 4-step animated how-it-works strip
  (first time ↔ next time), three measured proof numbers read from bench.json, one primary button (2-minute tour).
- **The screen reads left to right as ① Pick a chore → ② Watch it work → ③ What happened** (numbered headers).
- **"What happened" tells the run as a short story** in plain words (who did what, how we know it worked, what was
  learned). The old receipt is one click away under **Technical**, unchanged; the flight strip only shows there.
- Plain words everywhere a judge looks first: "JEV on its own / Big AI + JEV / Big AI alone", "Memory", "Past runs",
  "For judges", narrator lines, tour texts, approval card ("May JEV do this? Click “Delete”"; "No, don't" / "Yes, go ahead").
- Results bar: plain labels plus comparison bars (first time vs now; without JEV vs with JEV).
- Request card is pinned at the bottom of panel ① so Run is always visible; opening a recording fills in its own request.
- Display font Space Grotesk for headings; larger base type; no all-caps labels.
- Checked live: the 6-step tour (approve), a guarded delete (deny), the recordings site, the Technical view, phone size.

## Light, minimal theme (owner's request: no black background, less text, simple icons)
- Off-white page (#F5F6F8), white cards with hairline borders, dark text, one colour per role, no glows/gradients;
  indigo primary buttons. Colour classes were converted by a script (dark tints → light tints, pale text → readable shades).
- Line icons (lucide) replace emoji: one icon per idea (cloud AI, local AI, memory, check, guard, saved…) and per app.
- Two consistent names: **Cloud AI** (the big model) and **Local AI** (the small one). Modes: JEV alone / Cloud AI + JEV / Cloud AI alone.
- Text cut down: welcome = one headline + one line + 4 icons + 3 numbers + 1 button; story lines are a few words each;
  hints moved into ⓘ tooltips; results bar has 4 numbers; narrator lines are short.
- Checked: welcome, a live run, the full 6-step tour (approve), judges panel, memory panel, Technical view, replay, phone.
- **19:25 · Public site updated (owner approved)** with the light design: https://cosmosapien200.github.io/jev-flight-deck/ (secret scan passed, no-reply commit). Note: republishing re-picks the newest recordings, so links to single recordings change; the site link does not.
- **19:27 · Fix:** the public site's mission list was missing the realistic apps (curate only copied missions.json), so shared links to Mailpost/Basketly/Huddle runs showed an unrelated request. curate.py now adds those apps, listing only chores with a recording. Republished (owner approved).
- **Key rotation:** the captain now draws from a pool of Groq keys (`GROQ_API_KEYS` in the git-ignored `jev/.env`, 5 valid keys; one pasted key was rejected by Groq as invalid and left out). Each request uses the key that has rested longest; a key at its per-minute limit rests for the time Groq asks, a key out for the day rests until its quota is back (per model), a rejected key is dropped. The top bar shows "n/5 keys ready". Tested offline (fake Groq) and live (a 54K-token run rolled across all 5 keys).
- **Public live mode (built, not on air yet):** `cockpit/scripts/go_live.sh` opens a Cloudflare quick tunnel to the cockpit and writes its address to `live.json` on the public site, which then shows an "On air now · try it live" button. Visitors through the tunnel: examples only (no free prompts), values ≤ 40 plain characters, no access to the local model's API or turbulence, the Cloud AI can open only the cockpit's own test sites (no code-in-page or file tools), 8 runs per visitor per 10 min, a shorter turn limit, no local paths in health. Localhost keeps full control.
- **20:50 · ON AIR (owner approved):** cloudflared downloaded from Cloudflare's GitHub releases to ~/.local/bin; go_live.sh running (pid 1081575). Verified from outside: public mode on, local-model API 403, On-air button on the Pages site, a visitor run done in 1.6 s. Turbulence hidden for visitors.
