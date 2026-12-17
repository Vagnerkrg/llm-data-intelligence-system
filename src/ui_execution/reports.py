"""Reports for the Execution Dashboard gate (#106)."""
from __future__ import annotations

from .catalog import (
    COGNITIVE_STAGES, EXECUTION_STATUSES, FRONTEND_FILES, VIEW_STATES,
)
from .platform import UiExecutionPlatform


def summary_report(platform: UiExecutionPlatform) -> dict:
    return platform.summary()


def catalog_report() -> dict:
    return {
        "execution_statuses": list(EXECUTION_STATUSES),
        "view_states": list(VIEW_STATES),
        "cognitive_stages": list(COGNITIVE_STAGES),
        "frontend_files": list(FRONTEND_FILES),
        "cost": 0.0,
    }
