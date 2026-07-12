from dataclasses import dataclass


@dataclass
class Settings:
    """Defaults. The model settings are placeholders for the LLM layer we add
    after the deterministic core works."""
    model: str = "claude-opus-4-8"
    effort: str = "high"
    max_test_runs: int = 50
    test_timeout: int = 60
