"""Reports for the Cognitive Trace Visualization gate (#107)."""
from __future__ import annotations

from .catalog import (
    EVENT_CATEGORIES, EXECUTION_STATUSES, FRONTEND_FILES,
    TRACE_STAGES, VIEW_STATES,
)
from .platform import UiTracePlatform


def summary_report(platform: UiTracePlatform) -> dict:
    return platform.summary()


def catalog_report() -> dict:
    return {
        "execution_statuses": list(EXECUTION_STATUSES),
        "view_states": list(VIEW_STATES),
        "trace_stages": list(TRACE_STAGES),
        "event_categories": list(EVENT_CATEGORIES),
        "frontend_files": list(FRONTEND_FILES),
        "cost": 0.0,
    }
