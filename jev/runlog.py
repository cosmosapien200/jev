"""Structured, per-session JEV logs with immediate terminal updates."""
from __future__ import annotations

import json
import os
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any


class RunLogger:
    def __init__(self, directory: str | Path | None = None):
        root = Path(directory or os.environ.get(
            "JEV_LOG_DIR", Path(__file__).resolve().parents[1] / "results" / "logs" / "jev"
        ))
        root.mkdir(parents=True, exist_ok=True)
        now = datetime.now().astimezone()
        self.run_id = uuid.uuid4().hex[:10]
        self.path = root / f"jev-{now:%Y%m%d-%H%M%S}-{self.run_id}.jsonl"
        self._file = self.path.open("a", encoding="utf-8")
        self._lock = threading.Lock()
        self._seq = 0
        self.record("session.start", {"run_id": self.run_id, "log_file": str(self.path)})

    def record(self, event_type: str, details: dict[str, Any] | None = None) -> None:
        with self._lock:
            self._seq += 1
            event = {
                "seq": self._seq,
                "timestamp": datetime.now().astimezone().isoformat(timespec="milliseconds"),
                "run_id": self.run_id,
                "event": event_type,
                **(details or {}),
            }
            self._file.write(json.dumps(event, ensure_ascii=False, default=str) + "\n")
            self._file.flush()
            os.fsync(self._file.fileno())
        print(self._format_stdout(event), flush=True)

    def model_call(self, call) -> None:
        self.record("model.call", {
            "backend": getattr(call, "backend", ""),
            "model": getattr(call, "model", ""),
            "input_tokens": call.prompt_tokens,
            "output_tokens": call.output_tokens,
            "duration_ms": round(call.ms, 1),
            "input_messages": getattr(call, "input_messages", []),
            "response_schema": getattr(call, "schema", None),
            "raw_output": call.raw,
        })

    @staticmethod
    def _format_stdout(event: dict[str, Any]) -> str:
        n = f'{event["seq"]:04d}'
        kind = event["event"]
        if kind == "model.call":
            return (f'[{n}] MODEL {event.get("backend")}:{event.get("model")} '
                    f'input={event.get("input_tokens")} tokens '
                    f'output={event.get("output_tokens")} tokens '
                    f'{event.get("duration_ms")} ms')
        if kind == "model.error":
            return f'[{n}] MODEL ERROR {event.get("backend")}:{event.get("model")} {event.get("error")}'
        if kind == "browser.action":
            action = event.get("input", {})
            result = event.get("output", {})
            return (f'[{n}] TOOL browser.action {action.get("op")} '
                    f'{action.get("target") or action.get("id") or ""} '
                    f'-> {"ok" if result.get("ok") else result.get("error", "failed")}')
        if kind == "browser.observe":
            return (f'[{n}] TOOL browser.observe {event.get("url", "")} '
                    f'elements={event.get("element_count", 0)}')
        if kind == "browser.action_batch":
            return f'[{n}] TOOL browser.action_batch count={event.get("action_count", 0)}'
        if kind == "browser.action_batch.result":
            return (f'[{n}] TOOL browser.action_batch.result completed='
                    f'{event.get("completed_count", 0)}/{event.get("action_count", 0)} '
                    f'stopped={event.get("stopped_reason") or "no"}')
        if kind == "skill_cache.lookup":
            return f'[{n}] SKILL_CACHE lookup matches={event.get("matches", 0)}'
        if kind == "skill_cache.hit":
            return f'[{n}] SKILL_CACHE HIT {event.get("reason", "")}'
        if kind == "skill_cache.miss":
            return f'[{n}] SKILL_CACHE MISS {event.get("reason", "")}'
        if kind == "session.start":
            return f'[{n}] LOG_FILE {event.get("log_file", "")}'
        if kind == "task.finish":
            cache = "skill-cache hit" if event.get("used_cache") else "skill-cache miss"
            return (f'[{n}] TASK {event.get("status")} ({cache}; '
                    f'{event.get("input_tokens", 0)} in/{event.get("output_tokens", 0)} out) — '
                    f'{event.get("reason", "")}')
        if kind == "browser.navigate":
            output = event.get("output", {})
            return f'[{n}] BROWSER opened {output.get("url", "")} — {output.get("title", "")}'
        return f'[{n}] {kind.upper()} {json.dumps({k: v for k, v in event.items() if k not in ("seq", "timestamp", "run_id", "event")}, ensure_ascii=False, default=str)}'

    def close(self) -> None:
        if self._file.closed:
            return
        self.record("session.end", {"log_file": str(self.path)})
        self._file.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
