"""The (optional) LLM layer. It only ever explains a commit that the
deterministic engine has ALREADY proven guilty by test runs — it never decides
guilt. Two implementations behind one interface:

  MockExplainer   — free, offline heuristic (no API calls)
  ClaudeExplainer — real, uses claude-opus-4-8 (costs a fraction of a cent/run)
"""
import json
import os
from typing import Protocol, Tuple

from ..config import Settings


class Explainer(Protocol):
    def explain(self, diff: str, test_output: str, message: str) -> Tuple[str, str]:
        """Return (explanation, suggested_fix)."""
        ...


class MockExplainer:
    """Free. Reflects the changed lines back — clearly labelled as heuristic so
    it's never mistaken for real analysis. Lets the whole flow run at $0."""

    def explain(self, diff: str, test_output: str, message: str) -> Tuple[str, str]:
        removed = [l[1:].strip() for l in diff.splitlines()
                   if l.startswith("-") and not l.startswith("---")]
        added = [l[1:].strip() for l in diff.splitlines()
                 if l.startswith("+") and not l.startswith("+++")]
        lines = [f"- {r}" for r in removed[:4]] + [f"+ {a}" for a in added[:4]]
        explanation = (
            "[heuristic — no LLM] The regression was introduced by this change:\n"
            + "\n".join(lines)
        )
        fix = "Restore the previous behaviour of the lines above (revert this commit or the specific line)."
        return explanation, fix


class ClaudeExplainer:
    """Real explainer. Small, cheap call — reads one diff, returns why + fix."""

    def __init__(self, settings: Settings):
        self.settings = settings

    def explain(self, diff: str, test_output: str, message: str) -> Tuple[str, str]:
        import anthropic  # lazy: only needed in this mode

        client = anthropic.Anthropic()
        prompt = (
            "A git bisect PROVED the commit below introduced a bug: the test passes "
            "on its parent commit and fails on this one. In 2-3 sentences explain WHY "
            "this specific change causes the failure, then give a concrete fix.\n\n"
            f"Commit message: {message}\n\n"
            f"Failing test output:\n{test_output}\n\n"
            f"Commit diff:\n{diff}\n\n"
            'Respond ONLY as JSON: {"explanation": "...", "suggested_fix": "..."}'
        )
        resp = client.messages.create(
            model=self.settings.model,
            max_tokens=800,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(b.text for b in resp.content if b.type == "text").strip()
        try:
            data = json.loads(text)
            return data.get("explanation", text), data.get("suggested_fix", "")
        except json.JSONDecodeError:
            return text, ""


def build_explainer(mode: str, settings: Settings) -> Explainer:
    """mode: 'auto' | 'mock' | 'claude'. 'auto' uses Claude if a key + the SDK
    are available, otherwise falls back to the free mock."""
    if mode == "mock":
        return MockExplainer()
    if mode == "claude":
        return ClaudeExplainer(settings)
    # auto
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            import anthropic  # noqa: F401
            return ClaudeExplainer(settings)
        except ImportError:
            pass
    return MockExplainer()
