"""Reports for the security test suite gate (issue #99)."""
from __future__ import annotations

from .catalog import REQUIRED_SCENARIOS
from .platform import SecuritySuitePlatform


def summary_report(platform: SecuritySuitePlatform) -> dict:
    return platform.summary()


def catalog_report() -> dict:
    return {"areas": {area: list(scenarios) for area, scenarios
                      in REQUIRED_SCENARIOS.items()},
            "cost": 0.0}
