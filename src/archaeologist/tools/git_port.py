from typing import Protocol

from ..domain.models import Commit


class GitPort(Protocol):
    """The seam between our logic and git.

    The deterministic engine uses the destructive ops (checkout); the LLM layer
    will later use only the read-only ops (list_commits, get_diff) via MCP.
    Swap the implementation (subprocess today, a Git MCP client tomorrow)
    without touching the engine or agent.
    """

    def resolve(self, ref: str) -> str: ...
    def current_ref(self) -> str: ...
    def checkout(self, ref: str) -> None: ...
    def list_commits(self, good: str, bad: str) -> list[Commit]: ...
    def get_diff(self, sha: str) -> str: ...
