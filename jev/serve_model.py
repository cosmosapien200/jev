"""Launch a llama.cpp server for a JEV executor model preset.

usage: uv run python -m jev.serve_model <preset> [--port 8190]   (Ctrl-C to stop)
       uv run python -m jev.serve_model --list

Env: LLAMA_BIN (default ~/.models/engines/llama.cpp-mainline/build/bin)
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx

H = Path.home()
BIN = Path(os.environ.get("LLAMA_BIN", H / ".models/engines/llama.cpp-mainline/build/bin"))
OLL = H / ".ollama/models/blobs"
JEVM = H / ".models/models/jev"

DENSE = ["-ngl", "99", "-fa", "on", "-c", "32768", "-np", "1", "-b", "2048", "-ub", "2048", "-t", "6"]

PRESETS = {
    "ministral3-3b": [str(JEVM / "Ministral-3-3B-Instruct-2512-Q4_K_M.gguf"), *DENSE],
    "qwen3.5-4b": [str(OLL / "sha256-a9d0a3e1d8c91732a3812becd31f8d4a8ff57414903f226306069f0437e2ac50"), *DENSE],
    "gemma4-e4b": [str(JEVM / "gemma-4-E4B-it-Q4_K_M.gguf"), *DENSE],
    "qwen3.5-9b": [str(OLL / "sha256-02d45dc1cf451ba2475ac33b301c2dd8f985abe4c182ce04a1f2f5bf0260278d"), *DENSE],
    # small models (0.6-1.7B) for the "can a tiny executor do it?" comparison; 8-bit where downloaded
    "qwen3-0.6b": [str(JEVM / "Qwen3-0.6B-Q8_0.gguf"), *DENSE],
    "qwen3.5-0.8b": [str(JEVM / "Qwen3.5-0.8B-Q8_0.gguf"), *DENSE],
    "gemma3-1b": [str(OLL / "sha256-2f8c3d137f2496dcb4019e17a50f2974b89c1be1a742db3c80cc86f91cafeeef"), *DENSE],
    "llama3.2-1b": [str(JEVM / "Llama-3.2-1B-Instruct-Q8_0.gguf"), *DENSE],
    "qwen3-1.7b": [str(OLL / "sha256-3d0b790534fe4b79525fc3692950408dca41171676ed7e21db57af5c65ef6ab6"), *DENSE],
    # 35B MoE, ~3B active: experts in RAM with a GPU expert cache (settings from ~/.models/bench/RESULTS.md)
    "qwen4-35b-a3b": [str(H / ".models/models/Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf"),
                      "-ngl", "99", "-fa", "on", "-c", "32768", "-np", "1", "-cmoe",
                      "-ot", r"blk\.40\.ffn_.*=CUDA0", "-ot", "per_layer_token_embd=CPU",
                      "--load-mode", "mmap", "-ctk", "q8_0", "-ctv", "q8_0",
                      "--spec-type", "draft-mtp", "--spec-draft-n-max", "2",
                      "-t", "6", "-b", "2048", "-ub", "2048", "--moe-cache-mib", "3500", "--moe-cache-cpu-share", "0.5"],
}


def start(preset: str, port: int = 8190, log: Path | None = None) -> subprocess.Popen:
    args = PRESETS[preset]
    cmd = [str(BIN / "llama-server"), "-m", args[0], *args[1:], "--alias", "jev", "--host", "127.0.0.1",
           "--port", str(port), "--jinja", "--reasoning", "off", "--temp", "0", "--metrics"]
    env = {**os.environ, "LD_LIBRARY_PATH": f"{BIN}:{os.environ.get('LD_LIBRARY_PATH', '')}"}
    out = open(log, "w") if log else subprocess.DEVNULL
    p = subprocess.Popen(cmd, env=env, stdout=out, stderr=subprocess.STDOUT)
    deadline = time.time() + 600
    while time.time() < deadline:
        if p.poll() is not None:
            raise RuntimeError(f"llama-server exited ({p.returncode}); see {log}")
        try:
            if httpx.get(f"http://127.0.0.1:{port}/health", timeout=2).status_code == 200:
                return p
        except httpx.HTTPError:
            pass
        time.sleep(1)
    p.terminate()
    raise RuntimeError("llama-server did not become healthy")


def stop(p: subprocess.Popen):
    p.terminate()
    try:
        p.wait(20)
    except subprocess.TimeoutExpired:
        p.kill()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("preset", nargs="?")
    ap.add_argument("--port", type=int, default=8190)
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    if a.list or not a.preset:
        for k, v in PRESETS.items():
            print(f"{k:16s} {'OK ' if Path(v[0]).exists() else 'MISSING'} {v[0]}")
        sys.exit(0)
    proc = start(a.preset, a.port, Path(f"/tmp/jev-llama-{a.preset}.log"))
    print(f"{a.preset} ready on http://127.0.0.1:{a.port}  (pid {proc.pid})")
    try:
        proc.wait()
    except KeyboardInterrupt:
        stop(proc)
