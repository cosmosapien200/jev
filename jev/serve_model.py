"""Launch a llama.cpp server for a JEV executor model preset.

usage: uv run python -m jev.serve_model <preset> [--port 8190]   (Ctrl-C to stop)
       uv run python -m jev.serve_model --list
       uv run python -m jev.serve_model --download <preset>   (fetch its GGUF from Hugging Face)

Env:
  LLAMA_BIN   folder containing llama-server (default: ~/.models/engines/llama.cpp-mainline/build/bin,
              else whatever `llama-server` is on PATH)
  JEV_MODELS  folder for GGUF files (default ~/.models/models/jev)
A preset's model is taken from JEV_MODELS if the file is there, otherwise from the local Ollama
store if that model was pulled with Ollama.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import httpx

H = Path.home()
_DEFAULT_BIN = H / ".models/engines/llama.cpp-mainline/build/bin"
if os.environ.get("LLAMA_BIN"):
    BIN = Path(os.environ["LLAMA_BIN"])
elif (_DEFAULT_BIN / "llama-server").exists() or not shutil.which("llama-server"):
    BIN = _DEFAULT_BIN
else:
    BIN = Path(shutil.which("llama-server")).parent
JEVM = Path(os.environ.get("JEV_MODELS", H / ".models/models/jev"))
OLLAMA = H / ".ollama/models"


def ollama(name: str, tag: str) -> Path | None:
    """GGUF blob of a model pulled with Ollama (`ollama pull name:tag`), if present."""
    m = OLLAMA / "manifests/registry.ollama.ai/library" / name / tag
    if not m.exists():
        return None
    for layer in json.loads(m.read_text())["layers"]:
        if "model" in layer["mediaType"]:
            b = OLLAMA / "blobs" / layer["digest"].replace(":", "-")
            return b if b.exists() else None
    return None


def model(file: str, ollama_ref: tuple[str, str] | None = None) -> str:
    """JEV_MODELS/<file> if present, else the Ollama copy, else the expected JEV_MODELS path."""
    p = JEVM / file
    if not p.exists() and ollama_ref and (o := ollama(*ollama_ref)):
        return str(o)
    return str(p)


DENSE = ["-ngl", "99", "-fa", "on", "-c", "32768", "-np", "1", "-b", "2048", "-ub", "2048", "-t", "6"]

PRESETS = {
    "ministral3-3b": [model("Ministral-3-3B-Instruct-2512-Q4_K_M.gguf"), *DENSE],
    "qwen3.5-4b": [model("Qwen3.5-4B-Q4_K_M.gguf", ("qwen3.5", "4b")), *DENSE],
    "gemma4-e4b": [model("gemma-4-E4B-it-Q4_K_M.gguf"), *DENSE],
    "qwen3.5-9b": [model("Qwen3.5-9B-Q4_K_M.gguf", ("qwen3.5", "9b")), *DENSE],
    # small models (0.6-1.7B) for the "can a tiny executor do it?" comparison; 8-bit where downloaded
    "qwen3-0.6b": [model("Qwen3-0.6B-Q8_0.gguf"), *DENSE],
    "qwen3.5-0.8b": [model("Qwen3.5-0.8B-Q8_0.gguf"), *DENSE],
    "gemma3-1b": [model("gemma-3-1b-it-Q4_K_M.gguf", ("gemma3", "1b")), *DENSE],
    "llama3.2-1b": [model("Llama-3.2-1B-Instruct-Q8_0.gguf"), *DENSE],
    "qwen3-1.7b": [model("Qwen3-1.7B-Q4_K_M.gguf", ("qwen3", "1.7b")), *DENSE],
    # other non-thinking instruct models: 4B class (4-bit, like qwen3.5-4b) and 2B class (8-bit)
    "qwen3-4b-2507": [model("Qwen3-4B-Instruct-2507-Q4_K_M.gguf"), *DENSE],
    "phi4-mini": [model("microsoft_Phi-4-mini-instruct-Q4_K_M.gguf"), *DENSE],
    "granite4-micro": [model("granite-4.0-micro-Q4_K_M.gguf"), *DENSE],
    "qwen3.5-2b": [model("Qwen3.5-2B-Q8_0.gguf"), *DENSE],
    "gemma4-e2b": [model("gemma-4-E2B-it-Q4_K_M.gguf"), *DENSE],
    "lfm2-2.6b": [model("LFM2-2.6B-Q8_0.gguf"), *DENSE],
    # 35B MoE, ~3B active: experts in RAM with a GPU expert cache (settings from ~/.models/bench/RESULTS.md)
    "qwen4-35b-a3b": [str(H / ".models/models/Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf"),  # local only
                      "-ngl", "99", "-fa", "on", "-c", "32768", "-np", "1", "-cmoe",
                      "-ot", r"blk\.40\.ffn_.*=CUDA0", "-ot", "per_layer_token_embd=CPU",
                      "--load-mode", "mmap", "-ctk", "q8_0", "-ctv", "q8_0",
                      "--spec-type", "draft-mtp", "--spec-draft-n-max", "2",
                      "-t", "6", "-b", "2048", "-ub", "2048", "--moe-cache-mib", "3500", "--moe-cache-cpu-share", "0.5"],
}


# Hugging Face source of each preset's GGUF (repo, file), used by --download
SOURCES = {
    "qwen3.5-4b": ("unsloth/Qwen3.5-4B-GGUF", "Qwen3.5-4B-Q4_K_M.gguf"),
    "qwen3.5-9b": ("unsloth/Qwen3.5-9B-GGUF", "Qwen3.5-9B-Q4_K_M.gguf"),
    "qwen3-4b-2507": ("unsloth/Qwen3-4B-Instruct-2507-GGUF", "Qwen3-4B-Instruct-2507-Q4_K_M.gguf"),
    "qwen3.5-2b": ("unsloth/Qwen3.5-2B-GGUF", "Qwen3.5-2B-Q8_0.gguf"),
    "qwen3.5-0.8b": ("unsloth/Qwen3.5-0.8B-GGUF", "Qwen3.5-0.8B-Q8_0.gguf"),
    "qwen3-0.6b": ("Qwen/Qwen3-0.6B-GGUF", "Qwen3-0.6B-Q8_0.gguf"),
    "ministral3-3b": ("mistralai/Ministral-3-3B-Instruct-2512-GGUF", "Ministral-3-3B-Instruct-2512-Q4_K_M.gguf"),
    "gemma4-e4b": ("unsloth/gemma-4-E4B-it-GGUF", "gemma-4-E4B-it-Q4_K_M.gguf"),
    "gemma4-e2b": ("unsloth/gemma-4-E2B-it-GGUF", "gemma-4-E2B-it-Q4_K_M.gguf"),
    "phi4-mini": ("bartowski/microsoft_Phi-4-mini-instruct-GGUF", "microsoft_Phi-4-mini-instruct-Q4_K_M.gguf"),
    "granite4-micro": ("ibm-granite/granite-4.0-micro-GGUF", "granite-4.0-micro-Q4_K_M.gguf"),
    "lfm2-2.6b": ("LiquidAI/LFM2-2.6B-GGUF", "LFM2-2.6B-Q8_0.gguf"),
    "llama3.2-1b": ("bartowski/Llama-3.2-1B-Instruct-GGUF", "Llama-3.2-1B-Instruct-Q8_0.gguf"),
}


def download(preset: str) -> Path:
    """Fetch a preset's GGUF into JEV_MODELS and verify its SHA-256 against Hugging Face."""
    if preset not in SOURCES:
        raise SystemExit(f"no download source for {preset!r}; known: {', '.join(SOURCES)}")
    repo, file = SOURCES[preset]
    dest = JEVM / file
    if preset in PRESETS and Path(PRESETS[preset][0]).exists():
        print(f"already present: {PRESETS[preset][0]}")
        return Path(PRESETS[preset][0])
    JEVM.mkdir(parents=True, exist_ok=True)
    # IPv4 only: some networks time out on Hugging Face's IPv6 addresses
    tr = httpx.HTTPTransport(local_address="0.0.0.0", retries=3)
    with httpx.Client(transport=tr, follow_redirects=True, timeout=60) as c:
        tree = c.get(f"https://huggingface.co/api/models/{repo}/tree/main").raise_for_status().json()
        want = next(f["lfs"]["oid"] for f in tree if f["path"] == file)
        part, h, done = dest.with_suffix(".part"), hashlib.sha256(), 0
        with c.stream("GET", f"https://huggingface.co/{repo}/resolve/main/{file}") as r, open(part, "wb") as out:
            r.raise_for_status()
            total = int(r.headers.get("content-length", 0))
            for chunk in r.iter_bytes(1 << 20):
                out.write(chunk)
                h.update(chunk)
                done += len(chunk)
                if total:
                    print(f"\r{file}: {done * 100 // total}% of {total >> 20} MiB", end="", flush=True)
        print()
    if h.hexdigest() != want:
        part.unlink()
        raise SystemExit(f"checksum mismatch for {file}; deleted the download")
    part.rename(dest)
    print(f"OK {dest} (sha256 verified)")
    return dest


def start(preset: str, port: int = 8190, log: Path | None = None) -> subprocess.Popen:
    args = PRESETS[preset]
    if not (BIN / "llama-server").exists():
        raise RuntimeError(f"llama-server not found in {BIN}; set LLAMA_BIN (see INSTALL.md)")
    if not Path(args[0]).exists():
        raise RuntimeError(f"model file missing: {args[0]}; run: uv run python -m jev.serve_model --download {preset}")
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
    ap.add_argument("--download", action="store_true", help="download the preset's model and exit")
    a = ap.parse_args()
    if a.download:
        download(a.preset or "qwen3.5-4b")
        sys.exit(0)
    if a.list or not a.preset:
        print(f"llama-server: {BIN / 'llama-server'} ({'found' if (BIN / 'llama-server').exists() else 'MISSING'})")
        for k, v in PRESETS.items():
            print(f"{k:16s} {'OK     ' if Path(v[0]).exists() else 'MISSING'} {v[0]}")
        sys.exit(0)
    proc = start(a.preset, a.port, Path(f"/tmp/jev-llama-{a.preset}.log"))
    print(f"{a.preset} ready on http://127.0.0.1:{a.port}  (pid {proc.pid})")
    try:
        proc.wait()
    except KeyboardInterrupt:
        stop(proc)
