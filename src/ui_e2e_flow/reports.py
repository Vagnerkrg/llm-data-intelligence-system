"""Reports for the End-to-End Cognitive User Flow gate (issue #117)."""
from __future__ import annotations

from .catalog import REQUIRED_TOPICS
from .platform import UiE2eFlowPlatform


def summary_report(platform: UiE2eFlowPlatform) -> dict:
    return platform.summary()


def catalog_report() -> dict:
    return {"areas": {area: list(topics) for area, topics
                      in REQUIRED_TOPICS.items()},
            "cost": 0.0}
