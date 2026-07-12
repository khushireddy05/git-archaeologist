"""Publish a FixPlan as a pull request.

  MockPublisher      — free, no network. Prepares the PR (local revert branch)
                       and returns a preview of what WOULD be opened.
  GitHubMCPPublisher — opens the PR for real via a GitHub MCP server. Needs a
                       running server (GITHUB_MCP_COMMAND) + token. See README.
"""
import os
import shlex
from typing import Protocol

from .fix_planner import FixPlan


class PullRequestPort(Protocol):
    def open_pr(self, plan: FixPlan) -> dict: ...


class MockPublisher:
    def open_pr(self, plan: FixPlan) -> dict:
        return {
            "mode": "mock", "opened": False,
            "branch": plan.branch, "base": plan.base,
            "title": plan.title, "body": plan.body,
            "files": [f["path"] for f in plan.files],
            "repo": plan.repo_slug,
            "note": ("Preview only — the fix branch is prepared locally. "
                     "Use --open-pr github (with a token) to open it for real."),
        }


class GitHubMCPPublisher:
    """Real path via the GitHub MCP server. Not exercised in the offline demo."""

    def open_pr(self, plan: FixPlan) -> dict:
        import asyncio
        return asyncio.run(self._open(plan))

    async def _open(self, plan: FixPlan) -> dict:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        if not plan.repo_slug:
            raise RuntimeError("No 'origin' GitHub remote found on this repo.")
        owner, repo = plan.repo_slug.split("/", 1)

        cmd = os.environ.get("GITHUB_MCP_COMMAND")
        if not cmd:
            raise RuntimeError(
                "Set GITHUB_MCP_COMMAND to launch a GitHub MCP server "
                "(and provide a token via its env). See the README.")
        parts = shlex.split(cmd)
        params = StdioServerParameters(command=parts[0], args=parts[1:], env={**os.environ})

        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                await s.call_tool("create_branch", {
                    "owner": owner, "repo": repo,
                    "branch": plan.branch, "from_branch": plan.base})
                await s.call_tool("push_files", {
                    "owner": owner, "repo": repo, "branch": plan.branch,
                    "message": plan.title, "files": plan.files})
                pr = await s.call_tool("create_pull_request", {
                    "owner": owner, "repo": repo, "title": plan.title,
                    "head": plan.branch, "base": plan.base, "body": plan.body})
                text = pr.content[0].text if pr.content else ""
                return {"mode": "github", "opened": True,
                        "branch": plan.branch, "title": plan.title, "result": text[:400]}


def build_publisher(mode: str) -> PullRequestPort:
    return GitHubMCPPublisher() if mode == "github" else MockPublisher()
