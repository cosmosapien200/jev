#!/usr/bin/env bash
# Start the JEV Flight Deck. JEV_ROOT = the jev checkout whose engine the cockpit drives
# (default: a sibling "jev" folder next to this clone, else this clone itself).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" >/dev/null && pwd)"
REPO="$(dirname "$HERE")"
if [ -z "${JEV_ROOT:-}" ]; then
  if [ -d "$(dirname "$REPO")/jev/jev" ]; then JEV_ROOT="$(dirname "$REPO")/jev"; else JEV_ROOT="$REPO"; fi
fi
export JEV_ROOT
# API keys for the captain (GROQ_API_KEY, GEMINI_API_KEY) can live in cockpit/.env (git-ignored)
if [ -f "$HERE/.env" ]; then set -a; . "$HERE/.env"; set +a; fi
cd "$REPO"
exec uv run --project "$JEV_ROOT" --with fastapi --with 'uvicorn[standard]' python -m cockpit.server.app "$@"
