"""Analyse a MiniWoB++ run (results/miniwob/<model>/episodes.jsonl) for engine fixes and fine-tuning.

For every failed episode it decides, from logged facts only, whether the failure is the ENGINE's
(the model never had a fair chance: the thing to click was not shown to it, the page crashed, ...)
or the MODEL's (everything needed was on screen and it chose wrong, looped, or gave up). Engine
failures are fixed in code; model failures are what fine-tuning can address.

Writes (all generated):
  FAILURES.md            one table per label with links to the traces
  failures.jsonl         one line per failed episode with its labels and evidence
  sft_steps.jsonl        every model call of a SUCCESSFUL episode as {"messages": [system, user, assistant]},
                         ready as supervised fine-tuning data (filter or relabel as needed)
usage: uv run python -m bench.miniwob_analyze results/miniwob/qwen3.5-4b
"""
from __future__ import annotations

import html as htmlmod
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from jev.planner import SYSTEM_BATCH

QUOTED = re.compile(r'"([^"]+)"')


def page_text(p: Path) -> str:
    if not p.exists():
        return ""
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", p.read_text(), flags=re.S)
    return htmlmod.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t))).lower()


def seen_by_model(r: dict) -> str:
    """Everything the model was ever shown (element names, contexts, values, page texts)."""
    parts = []  # only the PAGE part: the TASK line repeats the instruction itself
    for e in r.get("trace", []):
        parts.append(e.get("user_prompt", "").split("\nPAGE:\n", 1)[-1])
    return "\n".join(parts).lower()


def labels_for(r: dict, run_dir: Path) -> tuple[list[str], dict]:
    L, ev = [], {}
    if r["success"]:
        return [], ev
    if r.get("error") or r.get("status") == "crash":
        return ["engine: crash/timeout"], {"error": r.get("error", "")}
    if r.get("needs_coordinates"):
        L.append("out of scope: needs coordinates/drag")
    trace = r.get("trace", [])
    shown = seen_by_model(r)
    text0 = page_text(run_dir / "pages" / r["episode"] / "start.html")
    # targets named in quotes, present on the page, but never shown to the model
    hidden = [q for q in QUOTED.findall(r["instruction"]) if q.lower().strip(".") in text0
              and q.lower().strip(".") not in shown]
    if hidden:
        L.append("engine: target on page but not shown to model")
        ev["hidden_targets"] = hidden
    if r.get("start_elements", 1) <= 1:
        L.append("engine: observer found (almost) no elements")
        ev["start_elements"] = r.get("start_elements")
    # the instruction refers to content the model cannot read (non-interactive text)
    if not hidden and re.search(r"\b(find|which|largest|smallest|count|read|table|answer|number of|how many|"
                                r"same|different|color|shape|word|letter|odd|even|sum|age|date)\b",
                                r["instruction"].lower()):
        L.append("maybe engine: task needs page text the model may not see")
    acts = [a.split(":")[0] for a in r.get("actions", [])]
    rep = Counter(acts).most_common(1)
    if rep and rep[0][1] >= 3:
        L.append("model: repeated the same action 3+ times")
        ev["repeated"] = rep[0]
    if any("you said done but verification failed" in e.get("user_prompt", "") for e in trace):
        L.append("model: claimed done but page disagreed")
    if r.get("env_done"):
        L.append("model: submitted a wrong answer")
    if "gave up" in (r.get("reason") or ""):
        L.append("model: gave up")
    if any("FAILED" in a for a in r.get("actions", [])):
        L.append("execution: an action failed")
        ev["failed_actions"] = [a for a in r["actions"] if "FAILED" in a][:3]
    if not [l for l in L if l.startswith(("engine", "model", "out of scope"))]:
        L.append("model: unclear (read the trace)")
    return L, ev


def main(run_dir: Path):
    rows = [json.loads(l) for l in (run_dir / "episodes.jsonl").read_text().splitlines()]
    fails, sft = [], []
    for r in rows:
        if r["success"]:
            for e in r.get("trace", []):
                sft.append({"episode": r["episode"], "step": e["step"], "messages": [
                    {"role": "system", "content": SYSTEM_BATCH},
                    {"role": "user", "content": e["user_prompt"]},
                    {"role": "assistant", "content": e["raw_output"]}]})
            continue
        L, ev = labels_for(r, run_dir)
        fails.append({"episode": r["episode"], "task": r["task"], "instruction": r["instruction"],
                      "labels": L, "evidence": ev, "reason": r.get("reason"), "reward": r.get("raw_reward"),
                      "calls": r.get("llm_calls")})
    (run_dir / "failures.jsonl").write_text("".join(json.dumps(f) + "\n" for f in fails))
    (run_dir / "sft_steps.jsonl").write_text("".join(json.dumps(s) + "\n" for s in sft))

    by_label = defaultdict(list)
    for f in fails:
        for l in f["labels"]:
            by_label[l].append(f)
    owner = Counter()
    for f in fails:
        if any(l.startswith("out of scope") for l in f["labels"]):
            owner["out of scope (coordinates/drag)"] += 1
        elif any(l.startswith("engine") for l in f["labels"]):
            owner["engine (fix in code)"] += 1
        else:
            owner["model (fine-tuning can help)"] += 1
    L = [f"# MiniWoB++ failure analysis: {run_dir.name}\n",
         "_Generated by `bench/miniwob_analyze.py` from `episodes.jsonl`; do not edit._\n",
         f"{len(rows)} episodes, {len(fails)} failed. Successful episodes gave {len(sft)} model calls of "
         "training data (`sft_steps.jsonl`).\n",
         "## Whose fault\n", "| owner | failed episodes |", "|---|---|"]
    L += [f"| {k} | {v} |" for k, v in owner.most_common()]
    L += ["", "An episode can have several labels. 'engine' wins over 'model': if the model was never shown the target, "
          "its choice is not evidence about the model.\n", "## Labels\n", "| label | episodes | tasks |", "|---|---|---|"]
    for l, fs in sorted(by_label.items(), key=lambda kv: -len(kv[1])):
        L.append(f"| {l} | {len(fs)} | {len({f['task'] for f in fs})} |")
    for l, fs in sorted(by_label.items(), key=lambda kv: -len(kv[1])):
        L += ["", f"## {l}\n", "| episode | instruction | evidence |", "|---|---|---|"]
        for f in fs:
            ev = "; ".join(f"{k}={v}" for k, v in f["evidence"].items())[:160].replace("|", "/")
            ins = f["instruction"][:90].replace("|", "/")
            L.append(f"| [{f['episode']}](traces/{f['episode']}.md) | {ins} | {ev} |")
    (run_dir / "FAILURES.md").write_text("\n".join(L) + "\n")
    print(json.dumps({"failed": len(fails), "owner": owner, "sft_steps": len(sft),
                      "labels": {k: len(v) for k, v in by_label.items()}}, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
