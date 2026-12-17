"""Reports for the UI Release Readiness gate (issue #118)."""
from __future__ import annotations

from .catalog import REQUIRED_TOPICS
from .platform import UiReleasePlatform


def summary_report(platform: UiReleasePlatform) -> dict:
    return platform.summary()


def catalog_report() -> dict:
    return {"areas": {area: list(topics) for area, topics
                      in REQUIRED_TOPICS.items()},
            "cost": 0.0}
