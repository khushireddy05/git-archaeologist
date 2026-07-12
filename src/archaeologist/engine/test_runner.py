import subprocess

from ..domain.enums import Verdict
from ..domain.models import TestVerdict
from ..tools.git_port import GitPort


class TestRunner:
    """Verifies whether the bug is present at a commit by actually running the
    test there. This is the ground truth — the LLM never overrides it."""

    def __init__(self, git: GitPort, repo: str, test_cmd: str, timeout: int = 60):
        self.git = git
        self.repo = str(repo)
        self.test_cmd = test_cmd
        self.timeout = timeout

    def run_at(self, sha: str) -> TestVerdict:
        self.git.checkout(sha)
        try:
            r = subprocess.run(
                self.test_cmd, shell=True, cwd=self.repo,
                capture_output=True, text=True, timeout=self.timeout,
            )
        except subprocess.TimeoutExpired:
            return TestVerdict(sha=sha, verdict=Verdict.SKIP, output="timeout")
        verdict = Verdict.GOOD if r.returncode == 0 else Verdict.BAD
        return TestVerdict(sha=sha, verdict=verdict, output=(r.stdout + r.stderr)[-500:])
