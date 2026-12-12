#!/usr/bin/env bash
# JEV setup: Python deps, headless Chromium, model check/download, tests.
# usage: ./scripts/setup.sh [--no-model] [--preset NAME]      (default preset: qwen3.5-4b)
# No sudo needed. Builds nothing: llama.cpp is installed separately (see INSTALL.md).
set -euo pipefail
cd "$(dirname "$0")/.."

PRESET=qwen3.5-4b
GET_MODEL=1
while [ $# -gt 0 ]; do
  case "$1" in
    --no-model) GET_MODEL=0 ;;
    --preset) PRESET="$2"; shift ;;
    -h|--help) sed -n '2,4p' "$0"; exit 0 ;;
    *) echo "unknown option: $1"; exit 1 ;;
  esac
  shift
done

step() { printf '\n== %s\n' "$*"; }

step "1/5 uv"
if ! command -v uv >/dev/null; then
  echo "uv is not installed. Install it (no sudo) with:"
  echo "  curl -LsSf https://astral.sh/uv/install.sh | sh"
  exit 1
fi
uv --version

step "2/5 Python environment (uv sync)"
uv sync

step "3/5 Headless Chromium for Playwright"
if ! uv run playwright install chromium; then
  echo "Chromium download failed. If it later fails to start, it may need system libraries:"
  echo "  sudo uv run playwright install-deps chromium     (run this yourself; it needs sudo)"
  exit 1
fi

step "4/5 Tests (no model needed)"
uv run pytest -q

step "5/5 Executor model"
uv run python -m jev.serve_model --list | head -1
if ! uv run python -m jev.serve_model --list | head -1 | grep -q "(found)"; then
  echo
  echo "llama-server was not found. Build llama.cpp (see INSTALL.md, step 3), then either put"
  echo "llama-server on your PATH or set LLAMA_BIN to the folder that contains it."
fi
if [ "$GET_MODEL" = 1 ]; then
  uv run python -m jev.serve_model --download "$PRESET"
else
  echo "skipping model download (--no-model)"
fi

printf '\nDone. Next:\n'
echo "  uv run python -m bench.run --configs macro -v                 # direct path, no model"
echo "  uv run python -m bench.run --preset $PRESET --configs batch -v  # with the local model"
