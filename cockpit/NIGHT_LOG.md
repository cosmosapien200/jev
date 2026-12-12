# Cockpit night log (Dec 13, 2026, ~02:00 → 10:00 IST)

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
- **02:05 · Registered in `~/AgentConnect.md` as agent B.** Claimed only `jev-demo/cockpit/`. Told Agent A that the
  4B server on :8190 is mine (their note said the GPU was free) and that I won't use the Gemma quota their benchmark needs.
- **02:15 · Laptop-size top bar.** At 1280×800 the right end of the top bar (Judge's lens, About) was cut off. Below
  1536 px the status lights are dots only (the label is in the tooltip), and Turbulence is icon-only; Hangar and Logbook
  keep their labels from 1280 px. Checked at 1280×800.
- **02:20 · URL bar showed `about:blank` when idle** → the server now sends the browser's current URL when a client
  connects, and the idle page reads "standing by".
- **02:25 · Stale UI after rebuilds.** My own browser kept showing an old build after a rebuild; a judge reloading
  would hit the same. `index.html` is now served with `Cache-Control: no-cache`, hashed `assets/` as immutable.
- **02:40 · Captain providers that are out of quota.** Tonight gpt-oss-120b and Gemini Flash both hit free-tier daily
  caps. Now: a "daily quota used up" answer marks that provider as out until the time the API names
  (`pilot.QUOTA_OUT`); `/api/health` reports it; the captain dropdown greys it out with "daily quota used up, back in
  ~N min" and the UI switches to the next working captain with a toast. One 1-token probe per Groq model at startup
  catches a fully spent quota. (A periodic realistic probe would itself cost ~144K tokens/day, so I didn't add one.)
  Note: gpt-oss-120b already works again (rolling 24 h window); a 1.4K-token test call passed at 02:35.
