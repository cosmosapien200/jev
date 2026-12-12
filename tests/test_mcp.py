"""End-to-end: spawn the JEV MCP server over stdio and drive it like an agent would."""
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from tests.test_browser import BASE, server  # noqa: F401  (reuse the site server fixture)

ROOT = Path(__file__).resolve().parent.parent


async def test_mcp_open_act_guard_confirm(tmp_path):
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "jev.mcp_server"], cwd=str(ROOT),
        env={"JEV_GUARD": "block", "JEV_SKILLS": str(tmp_path / "skills.json"),
             "PATH": "/usr/bin:/bin", "HOME": str(Path.home())})
    async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        names = {t.name for t in (await s.list_tools()).tools}
        assert names == {"jev_open", "jev_observe", "jev_act", "jev_task", "jev_confirm"}

        snap = (await s.call_tool("jev_open", {"url": f"{BASE}/chat.html"})).content[0].text
        assert 'button "Bob Kumar"' in snap

        res = await s.call_tool("jev_act", {"actions": [
            {"op": "click", "target": 'button "Bob Kumar"'},
            {"op": "fill", "target": 'textbox "Write a message"', "value": "On my way"},
            {"op": "click", "target": 'button "Send message"'}],
            "expect": {"text": "You: On my way"}})
        rep = json.loads(res.content[0].text)
        assert rep["status"] == "needs_confirmation" and "Send message" in rep["reason"]

        rep = json.loads((await s.call_tool("jev_confirm", {})).content[0].text)
        assert rep["status"] == "done", rep
        assert len(rep["actions"]) == 1  # only the blocked send ran; earlier steps not repeated

        assert (await s.call_tool("jev_confirm", {})).content[0].text == "nothing to confirm"
