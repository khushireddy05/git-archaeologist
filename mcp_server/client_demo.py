"""Proves the Git MCP server works over the real MCP protocol (stdio) — no
Anthropic API key needed. Spawns the server, lists its tools, and calls a
couple of them against the built-in demo repo.

Run:  .venv/bin/python mcp_server/client_demo.py
"""
import asyncio
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402


async def demo(repo: str, sha: str):
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).with_name("git_mcp_server.py"))],
        env={**os.environ, "GIT_REPO": repo},
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = (await session.list_tools()).tools
            print("Tools exposed by the Git MCP server (all read-only):")
            for t in tools:
                print(f"  • {t.name:<13} {t.description.splitlines()[0]}")

            print(f"\ncommit_info({sha[:7]}) via MCP:")
            info = await session.call_tool("commit_info", {"sha": sha})
            print("   " + info.content[0].text[:200])

            print(f"\nget_diff({sha[:7]}) via MCP:")
            diff = await session.call_tool("get_diff", {"sha": sha})
            for line in diff.content[0].text.splitlines():
                if line.startswith(("+", "-")) and not line.startswith(("+++", "---")):
                    print("   " + line)


if __name__ == "__main__":
    from fixtures.build_demo_repo import build
    info = build(str(ROOT / "demo-app"))
    print(f"Built demo repo; culprit is {info['culprit'][:7]}\n")
    asyncio.run(demo(info["repo"], info["culprit"]))
