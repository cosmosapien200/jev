"""A long-lived MCP stdio client: the cockpit talks to the real JEV MCP server (or the baseline
browser MCP server) exactly as any agent would, over the MCP protocol."""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVERS = {
    "jev": ["-m", "jev.mcp_server"],
    "baseline": ["-m", "bench.baseline_mcp"],
}


class McpProc:
    def __init__(self, kind: str, jev_root: Path, env: dict):
        self.kind, self.root, self.env = kind, jev_root, env
        self.session: ClientSession | None = None
        self.tools = []
        self.instructions = ""
        self._task = None
        self._ready = asyncio.Event()
        self._stop = asyncio.Event()
        self._err: BaseException | None = None
        self.lock = asyncio.Lock()

    async def start(self):
        self._task = asyncio.create_task(self._run())
        await asyncio.wait_for(self._ready.wait(), 60)
        if self._err:
            raise RuntimeError(f"{self.kind} MCP server failed to start: {self._err}")

    async def _run(self):
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(Path.home()), **self.env}
        params = StdioServerParameters(command=sys.executable, args=SERVERS[self.kind], cwd=str(self.root), env=env)
        try:
            async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
                init = await s.initialize()
                self.instructions = getattr(init, "instructions", None) or ""
                self.tools = (await s.list_tools()).tools
                self.session = s
                self._ready.set()
                await self._stop.wait()
        except BaseException as ex:  # noqa: BLE001
            while isinstance(ex, BaseExceptionGroup) and ex.exceptions:
                ex = ex.exceptions[0]
            self._err = ex
        finally:
            self.session = None
            self._ready.set()

    @property
    def alive(self) -> bool:
        return self.session is not None

    async def call(self, tool: str, args: dict, timeout: float = 150) -> str:
        if not self.session:
            raise RuntimeError(f"{self.kind} MCP server is not running" + (f": {self._err}" if self._err else ""))
        res = await asyncio.wait_for(self.session.call_tool(tool, args), timeout)
        return "\n".join(x.text for x in res.content if getattr(x, "type", "") == "text") or "(no text)"

    async def stop(self):
        self._stop.set()
        if self._task:
            try:
                await asyncio.wait_for(self._task, 10)
            except (asyncio.TimeoutError, Exception):  # noqa: BLE001
                self._task.cancel()
