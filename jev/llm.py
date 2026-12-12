"""Async LLM clients with schema-constrained JSON output and usage stats.

Backends
  LlamaCpp  llama.cpp `llama-server` (OpenAI-compatible, GBNF from JSON schema, prompt-prefix cache)
  Ollama    Ollama /api/chat with `format=<schema>`
Both expose `chat_json(messages, schema)` and record an LLMCall per request.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass

import httpx


@dataclass
class LLMCall:
    content: dict
    prompt_tokens: int
    output_tokens: int
    ms: float
    prompt_ms: float
    gen_ms: float
    cached_tokens: int = 0
    raw: str = ""        # exact text the model generated
    system: str = ""     # prompts, filled in by the planner (for tracing)
    user: str = ""
    backend: str = ""
    model: str = ""
    input_messages: list[dict] | None = None
    schema: dict | None = None


def _parse(txt: str) -> dict:
    try:
        return json.loads(txt)
    except json.JSONDecodeError:
        return {"actions": [], "status": "fail", "note": "invalid json: " + txt[:200]}


class LlamaCpp:
    def __init__(self, model: str = "jev", url: str | None = None, max_tokens: int = 512):
        self.model = model
        self.url = url or os.environ.get("JEV_LLM_URL", "http://127.0.0.1:8190")
        self.max_tokens = max_tokens
        self.client = httpx.AsyncClient(timeout=300)
        self.calls: list[LLMCall] = []
        self.on_event = None

    async def chat_json(self, messages: list[dict], schema: dict, images: list[str] | None = None,
                        max_tokens: int | None = None) -> LLMCall:
        if images:  # OpenAI-style multimodal content (needs --mmproj on the server)
            last = messages[-1]
            parts = [{"type": "text", "text": last["content"]}] + [
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b}"}} for b in images]
            messages = [*messages[:-1], {"role": last["role"], "content": parts}]
        body = {
            "model": self.model, "messages": messages, "temperature": 0, "seed": 0,
            "max_tokens": max_tokens or self.max_tokens, "cache_prompt": True,
            "response_format": {"type": "json_schema", "json_schema": {"name": "plan", "schema": schema}},
            "chat_template_kwargs": {"enable_thinking": False},
        }
        t0 = time.perf_counter()
        try:
            r = await self.client.post(f"{self.url}/v1/chat/completions", json=body)
        except Exception as ex:
            if self.on_event:
                self.on_event("model.error", {"backend": "llama.cpp", "model": self.model,
                                               "input_messages": messages, "response_schema": schema,
                                               "error": str(ex)})
            raise
        if r.status_code == 400:  # typically: prompt longer than the context window
            error = f"llama-server rejected request: {r.text[:200]}"
            if self.on_event:
                self.on_event("model.error", {"backend": "llama.cpp", "model": self.model,
                                               "input_messages": messages, "response_schema": schema,
                                               "duration_ms": round((time.perf_counter() - t0) * 1000, 1),
                                               "error": error})
            raise RuntimeError(error)
        try:
            r.raise_for_status()
        except Exception as ex:
            if self.on_event:
                self.on_event("model.error", {"backend": "llama.cpp", "model": self.model,
                                               "input_messages": messages, "response_schema": schema,
                                               "duration_ms": round((time.perf_counter() - t0) * 1000, 1),
                                               "http_status": r.status_code, "error": str(ex),
                                               "response_body": r.text[:2000]})
            raise
        d = r.json()
        ms = (time.perf_counter() - t0) * 1000
        tm = d.get("timings", {})
        u = d.get("usage", {})
        txt = d["choices"][0]["message"]["content"]
        call = LLMCall(_parse(txt), u.get("prompt_tokens", 0), u.get("completion_tokens", 0), ms,
                       tm.get("prompt_ms", 0.0), tm.get("predicted_ms", 0.0), tm.get("cache_n", 0), raw=txt,
                       backend="llama.cpp", model=self.model, input_messages=messages, schema=schema)
        self.calls.append(call)
        if self.on_event:
            self.on_event("model.call", {
                "backend": call.backend, "model": call.model,
                "input_tokens": call.prompt_tokens, "output_tokens": call.output_tokens,
                "duration_ms": round(call.ms, 1), "input_messages": messages,
                "response_schema": schema, "raw_output": txt,
            })
        return call

    async def warm(self):
        await self.chat_json([{"role": "user", "content": "Reply with {}"}], {"type": "object"}, max_tokens=8)
        self.calls.clear()

    async def aclose(self):
        await self.client.aclose()


class Ollama:
    def __init__(self, model: str = "qwen3.5:9b", num_ctx: int = 8192, keep_alive: str = "30m",
                 url: str | None = None):
        self.model = model
        self.num_ctx = num_ctx
        self.keep_alive = keep_alive
        self.url = url or os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
        self.client = httpx.AsyncClient(timeout=300)
        self.calls: list[LLMCall] = []
        self.on_event = None

    async def chat_json(self, messages: list[dict], schema: dict, images: list[str] | None = None,
                        max_tokens: int = 512) -> LLMCall:
        if images:
            messages = [*messages[:-1], {**messages[-1], "images": images}]
        body = {
            "model": self.model, "messages": messages, "stream": False, "think": False,
            "format": schema, "keep_alive": self.keep_alive,
            "options": {"temperature": 0, "num_ctx": self.num_ctx, "num_predict": max_tokens},
        }
        t0 = time.perf_counter()
        try:
            r = await self.client.post(f"{self.url}/api/chat", json=body)
        except Exception as ex:
            if self.on_event:
                self.on_event("model.error", {"backend": "ollama", "model": self.model,
                                               "input_messages": messages, "response_schema": schema,
                                               "error": str(ex)})
            raise
        try:
            r.raise_for_status()
        except Exception as ex:
            if self.on_event:
                self.on_event("model.error", {"backend": "ollama", "model": self.model,
                                               "input_messages": messages, "response_schema": schema,
                                               "duration_ms": round((time.perf_counter() - t0) * 1000, 1),
                                               "http_status": r.status_code, "error": str(ex),
                                               "response_body": r.text[:2000]})
            raise
        d = r.json()
        ms = (time.perf_counter() - t0) * 1000
        call = LLMCall(_parse(d["message"]["content"]), d.get("prompt_eval_count", 0), d.get("eval_count", 0), ms,
                       d.get("prompt_eval_duration", 0) / 1e6, d.get("eval_duration", 0) / 1e6,
                       raw=d["message"]["content"], backend="ollama", model=self.model,
                       input_messages=messages, schema=schema)
        self.calls.append(call)
        if self.on_event:
            self.on_event("model.call", {
                "backend": call.backend, "model": call.model,
                "input_tokens": call.prompt_tokens, "output_tokens": call.output_tokens,
                "duration_ms": round(call.ms, 1), "input_messages": messages,
                "response_schema": schema, "raw_output": call.raw,
            })
        return call

    async def warm(self):
        await self.client.post(f"{self.url}/api/generate", json={"model": self.model, "prompt": "", "keep_alive": self.keep_alive})

    async def aclose(self):
        await self.client.aclose()


def make_llm(spec: str):
    """'llamacpp' / 'llamacpp:<url>' / 'ollama:<model>'"""
    if spec.startswith("ollama:"):
        return Ollama(spec.split(":", 1)[1])
    if spec.startswith("llamacpp:"):
        return LlamaCpp(url=spec.split(":", 1)[1])
    return LlamaCpp()
