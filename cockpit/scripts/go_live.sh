#!/usr/bin/env bash
# Put this PC's live cockpit on the internet, and point the public replay site at it.
#
#   cockpit/scripts/go_live.sh        start a Cloudflare quick tunnel to the cockpit (port 8777), write its address
#                                     to live.json on the public site, and keep running; Ctrl-C takes it off air
#
# Needs: the cockpit running (cockpit/run.sh), the 4B model server, `cloudflared` (Arch: sudo pacman -S cloudflared)
# and `gh` logged in. Visitors who come through the tunnel get the public mode (server/app.py: examples only, no free
# prompts, no access to the local model's API, the browser kept on the cockpit's own test sites, a run limit per
# visitor). You, on localhost:8777, keep full control.
set -euo pipefail
PORT="${COCKPIT_PORT:-8777}"
NAME="${PAGES_REPO:-jev-flight-deck}"
OWNER="$(gh api user -q .login)"
LOG="$(mktemp -t jev-tunnel.XXXXXX)"

command -v cloudflared >/dev/null || { echo "cloudflared is not installed (Arch: sudo pacman -S cloudflared)"; exit 1; }
curl -sf -m 3 "http://127.0.0.1:$PORT/api/health" >/dev/null || { echo "the cockpit is not running on :$PORT (start cockpit/run.sh)"; exit 1; }

# live.json on the gh-pages branch: {"url": "...", "since": "..."} or {"url": null}
point() {
  local body sha
  body="$(printf '%s' "$1" | base64 -w0)"
  sha="$(gh api "repos/$OWNER/$NAME/contents/live.json?ref=gh-pages" -q .sha 2>/dev/null || true)"
  gh api -X PUT "repos/$OWNER/$NAME/contents/live.json" -f message="live demo: ${2}" -f branch=gh-pages \
    -f content="$body" ${sha:+-f sha="$sha"} \
    -f "committer[name]=$OWNER" -f "committer[email]=$OWNER@users.noreply.github.com" >/dev/null
}

cloudflared tunnel --no-autoupdate --url "http://127.0.0.1:$PORT" >"$LOG" 2>&1 &
TUN=$!
off() {
  echo; echo "taking the live demo off air…"
  kill "$TUN" 2>/dev/null || true
  point '{"url": null}' "off air" || true
  echo "off air."
}
trap off EXIT INT TERM

URL=""
for _ in $(seq 1 40); do
  URL="$(grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' "$LOG" | head -1 || true)"
  [ -n "$URL" ] && break
  sleep 1
done
[ -n "$URL" ] || { echo "the tunnel did not start:"; tail -20 "$LOG"; exit 1; }
for _ in $(seq 1 30); do curl -sf -m 5 "$URL/api/health" >/dev/null && break; sleep 2; done

point "{\"url\": \"$URL\", \"since\": \"$(date -u +%FT%TZ)\"}" "on air"
echo "ON AIR: $URL"
echo "The public site (https://$OWNER.github.io/$NAME/) shows an 'On air now' button within ~1 min."
echo "Ctrl-C to go off air."
wait "$TUN"
