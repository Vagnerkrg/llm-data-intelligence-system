"""Reports for the Query Interface gate (#105)."""
from __future__ import annotations

from .catalog import ERROR_KEYS, FRONTEND_FILES, QUERY_STATUSES
from .platform import UiQueryPlatform


def summary_report(platform: UiQueryPlatform) -> dict:
    return platform.summary()


def catalog_report() -> dict:
    return {"query_statuses": list(QUERY_STATUSES),
            "error_keys": list(ERROR_KEYS),
            "frontend_files": list(FRONTEND_FILES), "cost": 0.0}
