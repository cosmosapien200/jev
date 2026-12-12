# Installing JEV

JEV has three parts. Each can be installed on its own:

| part | needed for | install |
|---|---|---|
| Python package + headless Chromium | everything | `uv sync`, `playwright install chromium` |
| llama.cpp `llama-server` | the local executor model (`jev_task`, repairs, benchmark) | build from source (step 3) |
| a GGUF model file | the same | `python -m jev.serve_model --download` |

The direct path (`jev_act` with semantic targets), the test sites and all tests work **without** a model.

## Requirements

- Linux or macOS (tested on Arch Linux). Windows should work under WSL2 (not tested).
- Python 3.12. `uv` installs it for you if needed.
- For the executor model: an NVIDIA GPU with ≥ 6 GB VRAM (tested on an RTX 3060 12 GB), or Apple Silicon.
  CPU-only works but is about 10–20× slower (about 20 s per planning step instead of about 1 s).
- Disk: about 1 GB for Python packages and Chromium, plus 2.7 GB for the default model.
- No sudo, except possibly for Chromium's system libraries on a minimal Linux install (see Troubleshooting).

## Quick start

```bash
git clone https://github.com/cosmosapien200/jev.git
cd jev
./scripts/setup.sh            # steps 1, 2, 4 and the model download; prints what is missing
```

`setup.sh` does not build llama.cpp. If it reports `llama-server ... MISSING`, do step 3 and point
`LLAMA_BIN` at it. Use `./scripts/setup.sh --no-model` to skip the 2.7 GB download, and
`--preset <name>` to fetch another model (`uv run python -m jev.serve_model --list` shows them).

## Step by step

### 1. Install uv

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### 2. Python dependencies and Chromium

```bash
cd jev
uv sync
uv run playwright install chromium
uv run pytest -q              # 44 tests, about 30 s, no model needed
```

### 3. Build llama.cpp (for the local model)

```bash
git clone https://github.com/ggml-org/llama.cpp ~/src/llama.cpp
cd ~/src/llama.cpp
cmake -B build -DGGML_CUDA=ON          # NVIDIA. macOS: leave the flag out (Metal is on by default).
                                       # CPU only: leave it out too.
cmake --build build --config Release -j
export LLAMA_BIN=~/src/llama.cpp/build/bin     # add this line to ~/.bashrc or ~/.zshrc
```

The CUDA build needs the CUDA toolkit (`nvcc`). The launcher also finds `llama-server` on your `PATH`, so
llama.cpp installed by a package manager works as long as it is recent and built with GPU support. JEV
uses `--jinja`, `--reasoning off` and JSON-schema output, which need a 2026 build.

Check:

```bash
uv run python -m jev.serve_model --list      # first line must say "(found)"
```

### 4. Download the executor model

```bash
uv run python -m jev.serve_model --download qwen3.5-4b
```

This saves `Qwen3.5-4B-Q4_K_M.gguf` (2.7 GB) into `~/.models/models/jev` (change it with `JEV_MODELS`) and
checks its SHA-256 against Hugging Face. If you already pulled `qwen3.5:4b` with Ollama, the launcher uses
that copy and nothing is downloaded.

Note: the published results were measured with Ollama's `qwen3.5:4b` file. The download is a different
Q4_K_M build of the same model (unsloth's), so numbers may differ slightly.

### 5. Try it

```bash
# benchmark: starts llama-server, runs the test sites, stops it again
uv run python -m bench.run --preset qwen3.5-4b --configs batch -v

# the direct path, no model involved
uv run python -m bench.run --configs macro -v

# look at the test website yourself
cd sites && python3 -m http.server 8765        # open http://127.0.0.1:8765/chat.html
```

### 6. Optional: the MiniWoB++ benchmark

[MiniWoB++](https://github.com/Farama-Foundation/miniwob-plusplus) is a public set of about 125 small web tasks.
Clone it next to this repo (or point `MINIWOB_DIR` at its `miniwob/html` folder):

```bash
git clone --depth 1 https://github.com/Farama-Foundation/miniwob-plusplus.git ../miniwob-plusplus
uv run python -m bench.miniwob --preset qwen3.5-4b --seeds 3        # all tasks, ~1-2 hours
uv run python -m bench.miniwob --tasks click-button,enter-text --seeds 1 -v
```

Results and full logs go to `results/miniwob/<model>/` (see `SUMMARY.md` there). An interrupted run resumes
where it stopped; `--fresh` starts over.

### 7. Use it from Claude Code (MCP)

```bash
uv run python -m jev.serve_model qwen3.5-4b          # keep this running (port 8190)
claude mcp add jev -- uv run --directory "$PWD" python -m jev.mcp_server
```

Then ask Claude to use the `jev_*` tools. Settings (environment variables of the MCP server):

| variable | default | meaning |
|---|---|---|
| `JEV_HEADLESS` | `1` | `0` shows the browser window |
| `JEV_GUARD` | `block` | `allow` lets delete/send/pay clicks run without `jev_confirm` |
| `JEV_LLM` | `llamacpp` (= `http://127.0.0.1:8190`) | `llamacpp:<url>` or `ollama:<model>` |
| `JEV_SKILLS` | `~/.cache/jev_skills.json` | where remembered paths are stored |
| `LLAMA_BIN` | see step 3 | folder that contains `llama-server` |
| `JEV_MODELS` | `~/.models/models/jev` | folder for model files |

## Troubleshooting

| symptom | fix |
|---|---|
| Chromium fails to start: "error while loading shared libraries" | missing system libraries: `sudo uv run playwright install-deps chromium` (needs sudo; run it yourself) |
| `llama-server not found in …` | step 3, then `export LLAMA_BIN=<folder with llama-server>` |
| `model file missing … run: … --download <preset>` | run that command |
| Hugging Face download hangs | the downloader already forces IPv4. Check proxy settings, or download the file in a browser into `JEV_MODELS` |
| `request (… tokens) exceeds the available context size` | expected only for the conventional baseline on `news.html`. Otherwise raise `-c` in `jev/serve_model.py` |
| model calls take 10–20 s | llama.cpp was built without GPU support; rebuild with `-DGGML_CUDA=ON` |
| `bench.run` says port 8765 is in use | another benchmark or `http.server` is running; stop it or set `JEV_BENCH_PORT` |
