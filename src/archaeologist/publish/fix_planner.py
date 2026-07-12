"""Prepare a fix for the culprit. The fix is a *revert* of the culprit commit —
which is a real, correct fix, because the culprit was PROVEN (by test runs) to
be what introduced the bug. Deterministic, always applies (or reports a
conflict), never an LLM guess."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain.models import Commit
from ..tools.git_cli import GitCLI


@dataclass
class FixPlan:
    branch: str
    base: str
    title: str
    body: str
    files: list          # [{"path": str, "content": str}]
    repo_slug: str | None  # "owner/repo" if an origin GitHub remote exists


def build_fix_plan(git: GitCLI, culprit: Commit, test_cmd: str) -> FixPlan:
    base = git.current_branch() or git.resolve("HEAD")
    branch = f"fix/revert-{culprit.sha[:7]}"

    git.create_branch(branch, base)
    if not git.revert(culprit.sha):
        git.checkout(base)
        raise RuntimeError("Auto-revert hit a conflict — this fix needs a human.")

    files = [{"path": p, "content": git.read_file(p)} for p in git.files_changed(culprit.sha)]
    short = culprit.sha[:7]
    title = f'Revert "{culprit.message}" — it introduced a regression'
    body = (
        f"Commit `{short}` introduced a bug caught by `{test_cmd}` "
        f"(the test passes on its parent and fails on `{short}`).\n\n"
        f"This PR reverts that change.\n\n"
        f"— found automatically by 🕵️ Git Archaeologist"
    )
    return FixPlan(branch=branch, base=base, title=title, body=body,
                   files=files, repo_slug=git.github_slug())
