import argparse
import sys

from ..agent.explainer import build_explainer
from ..config import Settings
from ..domain.enums import Verdict
from ..engine.bisect import BisectEngine
from ..engine.test_runner import TestRunner
from ..publish.fix_planner import build_fix_plan
from ..publish.publisher import build_publisher
from ..tools.git_cli import GitCLI

_SYM = {
    Verdict.BAD: "BUG PRESENT ✗",
    Verdict.GOOD: "clean ✓",
    Verdict.SKIP: "skip –",
}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        prog="archaeologist",
        description="Find the commit that introduced a bug.",
    )
    p.add_argument("--repo", required=True, help="path to the git repository")
    p.add_argument("--test", required=True,
                   help="command that FAILS (non-zero exit) when the bug is present")
    p.add_argument("--good", required=True, help="a known-good ref (bug NOT present)")
    p.add_argument("--bad", default="HEAD", help="a known-bad ref (default: HEAD)")
    p.add_argument("--timeout", type=int, default=60)
    p.add_argument("--explainer", choices=["auto", "mock", "claude"], default="auto",
                   help="who explains the culprit: auto (Claude if a key is set, else mock)")
    p.add_argument("--open-pr", choices=["none", "mock", "github"], default="none",
                   help="prepare/open a revert PR for the culprit")
    args = p.parse_args(argv)

    git = GitCLI(args.repo)
    runner = TestRunner(git, args.repo, args.test, args.timeout)
    original = git.current_ref()

    print("\U0001f575️  Git Archaeologist")
    print(f"    repo: {args.repo}")
    print(f"    test: {args.test}\n")

    try:
        good, bad = git.resolve(args.good), git.resolve(args.bad)

        print("Confirming endpoints…")
        v_bad = runner.run_at(bad)
        print(f"  {bad[:7]} (HEAD): {_SYM[v_bad.verdict]}")
        if v_bad.verdict != Verdict.BAD:
            print("  ⚠️  Test passes at --bad; no bug to find.")
            return 1
        v_good = runner.run_at(good)
        print(f"  {good[:7]} (good): {_SYM[v_good.verdict]}")
        if v_good.verdict != Verdict.GOOD:
            print("  ⚠️  Test also fails at --good; pick an earlier good commit.")
            return 1

        print("\nSearching history…")
        engine = BisectEngine(
            git, runner,
            on_test=lambda c, v, span: print(f"  ↳ {c.sha[:7]} {_SYM[v.verdict]}   ({span} left)"),
        )
        culprit = engine.find(good, bad)

        print("\n✅ Culprit found:")
        print(f"   {culprit.sha[:7]}  {culprit.message}")
        print(f"   {culprit.author} · {culprit.date}\n")
        diff = git.get_diff(culprit.sha)
        print(_indent(diff))

        explainer = build_explainer(args.explainer, Settings())
        mode = type(explainer).__name__.replace("Explainer", "").lower()
        print(f"\n🧠 Analysis ({mode}):")
        explanation, fix = explainer.explain(diff, v_bad.output, culprit.message)
        print(_indent(explanation))
        if fix:
            print("\n💡 Suggested fix:")
            print(_indent(fix))

        if args.open_pr != "none":
            print(f"\n📬 Preparing fix PR ({args.open_pr})…")
            plan = build_fix_plan(git, culprit, args.test)
            result = build_publisher(args.open_pr).open_pr(plan)
            print(f"   branch: {result.get('branch')}  →  base: {result.get('base', '?')}")
            print(f"   title:  {result.get('title')}")
            if result.get("opened"):
                print(f"   ✅ PR opened: {result.get('result', '')}")
            else:
                print(f"   {result.get('note', '')}")
        return 0
    finally:
        git.checkout(original)


def _indent(text: str) -> str:
    return "\n".join("   " + line for line in text.splitlines())


if __name__ == "__main__":
    sys.exit(main())
