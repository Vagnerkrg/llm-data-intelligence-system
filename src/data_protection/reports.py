"""Summary report (#96): metadata only, never sensitive content."""
from __future__ import annotations


def summary_report(platform) -> dict:
    return platform.summary()
