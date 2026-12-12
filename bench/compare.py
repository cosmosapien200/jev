"""Run a compact, repeatable comparison across JEV execution paths.

Example: python -m bench.compare --llm ollama:qwen3.5:4b --reps 3
"""
from __future__ import annotations

import argparse
import sys

from .run import main as run_benchmark


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--llm", default="ollama:qwen3.5:4b", help="Ollama or llama.cpp backend spec")
    parser.add_argument("--tasks", default="table_role,adversarial_redirect,chat_send,shop_multipage",
                        help="comma-separated benchmark task names")
    parser.add_argument("--reps", type=int, default=3)
    parser.add_argument("--out", default="")
    args = parser.parse_args()
    sys.argv = ["bench.run", "--llm", args.llm,
                "--configs", "step_compact,batch,cache,macro",
                "--tasks", args.tasks, "--reps", str(args.reps), "-v"]
    if args.out:
        sys.argv.extend(["--out", args.out])
    run_benchmark()


if __name__ == "__main__":
    main()
