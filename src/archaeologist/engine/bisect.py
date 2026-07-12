from typing import Callable, Optional

from ..domain.enums import Verdict
from ..domain.models import Commit, TestVerdict
from ..engine.test_runner import TestRunner
from ..tools.git_port import GitPort

# Callback so the CLI/UI can render each test as it happens (live timeline).
OnTest = Callable[[Commit, TestVerdict, int], None]
# Strategy that picks which index in the window [lo, hi-1] to test next.
PickStrategy = Callable[[list[Commit], int, int], int]


class BisectEngine:
    """Deterministic core: binary search over history to find the first BAD
    commit. No AI here — correctness never depends on the LLM.

    The `pick` hook is where the LLM's suspect-ranking will plug in later.
    Whatever commit it picks, the test result still decides GOOD/BAD, so a bad
    suggestion only costs an extra run — never a wrong answer.
    """

    def __init__(self, git: GitPort, runner: TestRunner,
                 on_test: Optional[OnTest] = None,
                 pick: Optional[PickStrategy] = None,
                 max_runs: int = 50):
        self.git = git
        self.runner = runner
        self.on_test = on_test
        self.pick = pick or (lambda commits, lo, hi: (lo + hi) // 2)  # midpoint
        self.max_runs = max_runs

    def find(self, good: str, bad: str) -> Commit:
        commits = self.git.list_commits(good, bad)
        if not commits:
            raise ValueError("No commits between --good and --bad.")

        # Invariant: everything <= good is GOOD; commits[-1] (== bad) is BAD.
        # Find the smallest index that is BAD -> that's the culprit.
        lo, hi = 0, len(commits) - 1
        runs = 0
        while lo < hi and runs < self.max_runs:
            want = self.pick(commits, lo, hi)
            want = max(lo, min(hi - 1, want))  # keep in untested window [lo, hi-1]

            idx, verdict = self._classify_near(commits, want, lo, hi)
            runs += self._runs_used  # each classify may cost >1 test on SKIP
            if idx is None:
                break  # nothing classifiable in the window; stop early

            if verdict == Verdict.BAD:
                hi = idx
            else:  # GOOD
                lo = idx + 1

        return commits[lo]

    def _classify_near(self, commits, want, lo, hi):
        """Test `want`; if SKIP, scan outward for the nearest classifiable
        commit. Returns (index, verdict) or (None, None). Sets _runs_used."""
        order = [want] + [
            i for d in range(1, hi - lo)
            for i in (want + d, want - d)
            if lo <= i <= hi - 1
        ]
        self._runs_used = 0
        for i in order:
            v = self.runner.run_at(commits[i].sha)
            self._runs_used += 1
            if self.on_test:
                self.on_test(commits[i], v, hi - lo)
            if v.verdict != Verdict.SKIP:
                return i, v.verdict
        return None, None
