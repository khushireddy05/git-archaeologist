"""A read-only Git MCP server.

Exposes git as MCP tools so an LLM agent can *read* history to reason about a
bug — but ONLY read. The destructive operations (checkout, running tests) are
deliberately NOT exposed here; they stay in the deterministic engine. That's
least-privilege for agent tools: the model can look, it can't touch.

The tool bodies delegate to the same GitCLI the engine uses, so there's one
implementation of git access, consumed two ways.

Run standalone (stdio transport):
    GIT_REPO=/path/to/repo python mcp_server/git_mcp_server.py
"""
import os
import sys
from pathlib import Path

# make the archaeologist package importable when run as a script
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mcp.server.fastmcp import FastMCP  # noqa: E402

from archaeologist.tools.git_cli import GitCLI  # noqa: E402

REPO = os.environ.get("GIT_REPO") or (sys.argv[1] if len(sys.argv) > 1 else ".")
git = GitCLI(REPO)
mcp = FastMCP("git-archaeologist")


@mcp.tool()
def list_commits(good: str, bad: str = "HEAD") -> list[dict]:
    """List commits after `good` up to `bad` (oldest first). Read-only."""
    return [vars(c) for c in git.list_commits(git.resolve(good), git.resolve(bad))]


@mcp.tool()
def get_diff(sha: str) -> str:
    """Return the unified diff that a commit introduced. Read-only."""
    return git.get_diff(sha)


@mcp.tool()
def commit_info(sha: str) -> dict:
    """Return metadata for a commit (author, date, subject, body). Read-only."""
    return git.commit_info(sha)


@mcp.tool()
def blame(path: str, line: int) -> str:
    """Show `git blame` for a single line of a file. Read-only."""
    return git.blame(path, line)


if __name__ == "__main__":
    mcp.run()  # stdio transport by default
