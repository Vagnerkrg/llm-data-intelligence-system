"""Reports for the Cognitive Dashboard gate (issue #116)."""
from __future__ import annotations

from .catalog import REQUIRED_TOPICS
from .platform import UiCognitiveDashboardPlatform


def summary_report(platform: UiCognitiveDashboardPlatform) -> dict:
    return platform.summary()


def catalog_report() -> dict:
    return {"areas": {area: list(topics) for area, topics
                      in REQUIRED_TOPICS.items()},
            "cost": 0.0}
