#!/usr/bin/env bash
# Publish the recorded (replay-only) Flight Deck as a public static site on GitHub Pages.
#
# The jev repo is private, and Pages on a private repo needs a paid plan, so this pushes ONLY the built site
# (cockpit/web/dist: the UI + curated recordings, no source, no keys) to the gh-pages branch of a separate
# PUBLIC repo, then turns Pages on for it. Run it again to update the site.
#
#   cockpit/scripts/publish_pages.sh [repo-name]      (default: jev-flight-deck, under your gh account)
#
# Before publishing it re-exports the recordings and rebuilds, and refuses to publish if anything key-shaped
# (Groq gsk_..., Google AIza...) or the contents of jev/.env appear in the build.
set -euo pipefail
NAME="${1:-jev-flight-deck}"
HERE="$(cd "$(dirname "$0")/.." >/dev/null && pwd)"        # cockpit/
REPO_ROOT="$(dirname "$HERE")"
JEV_ROOT="${JEV_ROOT:-$(dirname "$REPO_ROOT")/jev}"
OWNER="$(gh api user -q .login)"

echo "1/4 re-export recordings and build"
(cd "$REPO_ROOT" && JEV_ROOT="$JEV_ROOT" uv run -q --project "$JEV_ROOT" --with pillow python cockpit/scripts/curate.py)
(cd "$HERE/web" && bun run build >/dev/null)
DIST="$HERE/web/dist"

echo "2/4 secret scan"
if grep -rqE 'gsk_[A-Za-z0-9]{20}|AIza[0-9A-Za-z_-]{30}' "$DIST"; then echo "refusing: key-shaped string in $DIST"; exit 1; fi
if [ -f "$JEV_ROOT/.env" ]; then
  while IFS='=' read -r k v; do
    [ -n "${v:-}" ] && [ "${#v}" -ge 12 ] && grep -rqF -- "${v:0:12}" "$DIST" && { echo "refusing: $k value found in $DIST"; exit 1; }
  done < <(grep -v '^#' "$JEV_ROOT/.env")
fi

echo "3/4 push dist to $OWNER/$NAME (gh-pages)"
gh repo view "$OWNER/$NAME" >/dev/null 2>&1 || gh repo create "$OWNER/$NAME" --public \
  --description "JEV Flight Deck: recorded runs of the JEV browser MCP server (replay)" >/dev/null
TMP="$(mktemp -d)"
cp -r "$DIST"/. "$TMP"/
touch "$TMP/.nojekyll"                                    # serve files as-is
# keep the live-demo pointer that scripts/go_live.sh maintains (this push replaces the whole branch)
gh api "repos/$OWNER/$NAME/contents/live.json?ref=gh-pages" -q .content 2>/dev/null | base64 -d > "$TMP/live.json" 2>/dev/null \
  || echo '{"url": null}' > "$TMP/live.json"
[ -s "$TMP/live.json" ] || echo '{"url": null}' > "$TMP/live.json"
# commit as the GitHub no-reply identity, so no personal email address ends up in a public repo
(cd "$TMP" && git init -q -b gh-pages && git add -A \
  && git -c user.name="$OWNER" -c user.email="$OWNER@users.noreply.github.com" commit -qm "Flight Deck replay site $(date -u +%FT%TZ)" \
  && git push -qf "https://github.com/$OWNER/$NAME.git" gh-pages)
rm -rf "$TMP"

echo "4/4 enable Pages"
gh api -X POST "repos/$OWNER/$NAME/pages" -f "source[branch]=gh-pages" -f "source[path]=/" >/dev/null 2>&1 || true
echo "done: https://$OWNER.github.io/$NAME/  (first deploy takes ~1 min)"
