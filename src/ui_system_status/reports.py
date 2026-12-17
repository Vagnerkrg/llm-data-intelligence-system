"""Reports for the UI system status gate (issue #114)."""
from __future__ import annotations

from .catalog import REQUIRED_TOPICS
from .platform import UiSystemStatusPlatform


def summary_report(platform: UiSystemStatusPlatform) -> dict:
    return platform.summary()


def catalog_report() -> dict:
    return {"areas": {area: list(topics) for area, topics
                      in REQUIRED_TOPICS.items()},
            "cost": 0.0}
