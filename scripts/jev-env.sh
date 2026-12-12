# Source this file from the repository root to use its local llama.cpp build/model.
JEV_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export LLAMA_BIN="$JEV_ROOT/.runtime/llama.cpp/build/bin"
export JEV_MODELS="$JEV_ROOT/.runtime/models"
export JEV_LLM="ollama:jev-qwen3.5-4b"
