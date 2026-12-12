#!/usr/bin/env bash
# Run the benchmark for every model preset, one at a time (each gets the whole GPU).
set -u
cd "$(dirname "$0")/.."
CONFIGS=${CONFIGS:-step_full,batch,cache}
for p in "$@"; do
  echo "=== $p $(date +%T)"
  uv run python -m bench.run --preset "$p" --configs "$CONFIGS" --reps "${REPS:-1}" --out "results/sweep/$p.json" 2>&1 | grep -E '^\||loaded|saved|Error|error' 
done
echo SWEEP_DONE
