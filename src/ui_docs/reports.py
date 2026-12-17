"""Reports for the UI documentation gate (issue #113)."""
from __future__ import annotations

from .catalog import MODULE_DOCS, REQUIRED_TOPICS
from .platform import UiDocsPlatform


def summary_report(platform: UiDocsPlatform) -> dict:
    return platform.summary()


def catalog_report() -> dict:
    return {"areas": {area: list(topics) for area, topics
                      in REQUIRED_TOPICS.items()},
            "module_docs": dict(MODULE_DOCS),
            "cost": 0.0}
