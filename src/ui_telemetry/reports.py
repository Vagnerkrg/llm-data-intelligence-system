"""Reports for the UI performance & telemetry gate (issue #115)."""
from __future__ import annotations

from .catalog import REQUIRED_TOPICS
from .platform import UiTelemetryPlatform


def summary_report(platform: UiTelemetryPlatform) -> dict:
    return platform.summary()


def catalog_report() -> dict:
    return {"areas": {area: list(topics) for area, topics
                      in REQUIRED_TOPICS.items()},
            "cost": 0.0}
