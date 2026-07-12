from dataclasses import dataclass

from .enums import Verdict


@dataclass
class Commit:
    sha: str
    author: str
    date: str
    message: str


@dataclass
class TestVerdict:
    sha: str
    verdict: Verdict
    output: str = ""


@dataclass
class Culprit:
    commit: Commit
    explanation: str = ""      # filled by the LLM layer later
    suggested_fix: str = ""    # filled by the LLM layer later
