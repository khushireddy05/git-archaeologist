"""Build a tiny git repo with a PLANTED bug, so we have something to find.

The bug: token validation is changed from `exp >= now` to `exp > now`, which
wrongly rejects a token that expires at exactly the current moment. A committed
check script fails (non-zero exit) whenever the bug is present.
"""
import shutil
import subprocess
import sys
from pathlib import Path

GOOD_AUTH = (
    "def is_valid(exp, now):\n"
    "    # a token is valid up to AND INCLUDING its expiry moment\n"
    "    return exp >= now\n"
)
BUG_AUTH = (
    "def is_valid(exp, now):\n"
    "    # BUG: '>' wrongly rejects a token expiring exactly now\n"
    "    return exp > now\n"
)
CHECK = (
    "from auth import is_valid\n"
    "assert is_valid(100, 100) is True, 'token expiring exactly now must be valid'\n"
    "assert is_valid(50, 100) is False\n"
    "print('ok')\n"
)


def _run(args, cwd):
    subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True)


def _commit(repo, msg):
    _run(["git", "add", "-A"], repo)
    _run(["git", "-c", "user.email=demo@example.com", "-c", "user.name=Demo Dev",
          "commit", "-q", "-m", msg], repo)


def _head(repo):
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo,
                          capture_output=True, text=True).stdout.strip()


def build(path: str = "demo-app") -> dict:
    repo = Path(path).resolve()
    if repo.exists():
        shutil.rmtree(repo)
    repo.mkdir(parents=True)
    _run(["git", "init", "-q", "-b", "main"], repo)

    # c1 — good baseline
    (repo / ".gitignore").write_text("__pycache__/\n")
    (repo / "auth.py").write_text(GOOD_AUTH)
    (repo / "check.py").write_text(CHECK)
    (repo / "README.md").write_text("# demo-app\nToken validation service.\n")
    _commit(repo, "init: token validation service")
    good = _head(repo)

    # c2, c3 — unrelated changes
    (repo / "README.md").write_text("# demo-app\nToken validation service.\n\n## Usage\n...\n")
    _commit(repo, "docs: add usage section")
    (repo / "utils.py").write_text("def clamp(x, lo, hi):\n    return max(lo, min(hi, x))\n")
    _commit(repo, "feat: add clamp helper")

    # c4 — THE BUG (disguised as a harmless refactor)
    (repo / "auth.py").write_text(BUG_AUTH)
    _commit(repo, "refactor: tidy token validation")
    culprit = _head(repo)

    # c5, c6 — more unrelated changes on top
    (repo / "utils.py").write_text(
        "def clamp(x, lo, hi):\n    return max(lo, min(hi, x))\n\n"
        "def pct(a, b):\n    return 100 * a / b\n"
    )
    _commit(repo, "feat: add pct helper")
    (repo / "README.md").write_text(
        "# demo-app\nToken validation service.\n\n## Usage\n...\n\n## License\nMIT\n"
    )
    _commit(repo, "docs: add license note")
    bad = _head(repo)

    # use the current interpreter so the test command works on any machine
    test_cmd = f'"{sys.executable}" check.py'
    return {"repo": str(repo), "good": good, "bad": bad,
            "culprit": culprit, "test": test_cmd}


if __name__ == "__main__":
    info = build()
    print("Built demo repo with a planted bug:\n")
    print(f"  repo:   {info['repo']}")
    print(f"  good:   {info['good'][:7]}  (validation works)")
    print(f"  HEAD:   {info['bad'][:7]}  (bug present)")
    print(f"  test:   {info['test']}")
    print(f"  (spoiler) the bug is really in {info['culprit'][:7]}"
          " — let's see if the tool finds it.\n")
    print("Run the archaeologist:")
    print("  PYTHONPATH=src python -m archaeologist.cli.main \\")
    print(f'    --repo "{info["repo"]}" --test "{info["test"]}" --good {info["good"][:7]}')
