"""Reports for the security documentation gate (issue #100)."""
from __future__ import annotations

from .catalog import MODULE_DOCS, REQUIRED_TOPICS
from .platform import SecurityDocsPlatform


def summary_report(platform: SecurityDocsPlatform) -> dict:
    return platform.summary()


def catalog_report() -> dict:
    return {"areas": {area: list(topics) for area, topics
                      in REQUIRED_TOPICS.items()},
            "module_docs": dict(MODULE_DOCS),
            "cost": 0.0}
