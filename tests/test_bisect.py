from fixtures.build_demo_repo import build

from archaeologist.engine.bisect import BisectEngine
from archaeologist.engine.test_runner import TestRunner
from archaeologist.tools.git_cli import GitCLI


def test_finds_the_planted_bug(tmp_path):
    info = build(str(tmp_path / "demo-app"))
    git = GitCLI(info["repo"])
    runner = TestRunner(git, info["repo"], info["test"], timeout=30)
    engine = BisectEngine(git, runner)
    try:
        culprit = engine.find(info["good"], info["bad"])
        assert culprit.sha == info["culprit"]
    finally:
        git.checkout("main")
