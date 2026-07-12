from enum import Enum


class Verdict(str, Enum):
    """Result of running the target test at a single commit."""
    GOOD = "good"   # test passes  -> bug not present here
    BAD = "bad"     # test fails    -> bug present here
    SKIP = "skip"   # couldn't classify (build error / timeout)
