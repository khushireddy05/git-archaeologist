from __future__ import annotations

import re
import subprocess
from pathlib import Path

from ..domain.models import Commit

_SEP = "\x1f"  # unit separator — safe field delimiter for git --format
_IDENT = ["-c", "user.email=archaeologist@local", "-c", "user.name=Git Archaeologist"]


class GitCLI:
    """Real GitPort implementation backed by the `git` CLI."""

    def __init__(self, repo: str):
        self.repo = str(repo)

    def _run(self, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git", *args], cwd=self.repo,
            capture_output=True, text=True, check=check,
        )

    def resolve(self, ref: str) -> str:
        return self._run("rev-parse", ref).stdout.strip()

    def current_ref(self) -> str:
        # branch name if on a branch, else the raw sha (so we can restore later)
        r = self._run("symbolic-ref", "-q", "--short", "HEAD", check=False)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
        return self.resolve("HEAD")

    def checkout(self, ref: str) -> None:
        self._run("checkout", "-q", ref)

    def list_commits(self, good: str, bad: str) -> list[Commit]:
        # commits AFTER `good` up to and including `bad`, oldest -> newest
        fmt = _SEP.join(["%H", "%an", "%ad", "%s"])
        out = self._run("log", "--reverse", "--date=short",
                        f"--format={fmt}", f"{good}..{bad}").stdout
        commits: list[Commit] = []
        for line in out.splitlines():
            if not line.strip():
                continue
            sha, author, date, message = line.split(_SEP)
            commits.append(Commit(sha=sha, author=author, date=date, message=message))
        return commits

    def get_diff(self, sha: str) -> str:
        return self._run("show", "--date=short", sha).stdout

    def commit_info(self, sha: str) -> dict:
        fmt = _SEP.join(["%H", "%an", "%ae", "%ad", "%s", "%b"])
        out = self._run("show", "-s", "--date=short", f"--format={fmt}", sha).stdout
        keys = ["sha", "author", "email", "date", "subject", "body"]
        return dict(zip(keys, [p.strip() for p in out.split(_SEP)]))

    def blame(self, path: str, line: int) -> str:
        return self._run("blame", "-L", f"{line},{line}", path).stdout.strip()

    # --- write ops (used by the fix/PR flow — NOT exposed to the LLM) --------
    def current_branch(self) -> str:
        r = self._run("symbolic-ref", "-q", "--short", "HEAD", check=False)
        return r.stdout.strip()

    def create_branch(self, name: str, base: str = "HEAD") -> None:
        self._run("checkout", "-q", "-B", name, base)

    def revert(self, sha: str) -> bool:
        """Revert a commit (auto-commit). Returns False on conflict (aborts)."""
        r = self._run(*_IDENT, "revert", "--no-edit", sha, check=False)
        if r.returncode != 0:
            self._run("revert", "--abort", check=False)
            return False
        return True

    def files_changed(self, sha: str) -> list[str]:
        out = self._run("show", "--name-only", "--format=", sha).stdout
        return [line for line in out.splitlines() if line.strip()]

    def read_file(self, path: str) -> str:
        return (Path(self.repo) / path).read_text()

    def github_slug(self) -> str | None:
        r = self._run("remote", "get-url", "origin", check=False)
        if r.returncode != 0:
            return None
        m = re.search(r"github\.com[:/]([^/]+)/(.+?)(?:\.git)?$", r.stdout.strip())
        return f"{m.group(1)}/{m.group(2)}" if m else None
