"""Reports for the UI Application Shell gate (issue #102)."""
from __future__ import annotations

from .catalog import (BREAKPOINTS_PX, ENVIRONMENTS, FRONTEND_FILES)
from .platform import UiShellPlatform


def summary_report(platform: UiShellPlatform) -> dict:
    return platform.summary()


def catalog_report() -> dict:
    return {"breakpoints_px": list(BREAKPOINTS_PX),
            "environments": list(ENVIRONMENTS),
            "frontend_files": list(FRONTEND_FILES),
            "cost": 0.0}
