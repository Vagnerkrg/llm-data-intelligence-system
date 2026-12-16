"""Reports for the API Client Layer gate (issue #103)."""
from __future__ import annotations

from .catalog import ENDPOINTS, ERROR_KINDS, FRONTEND_FILES, METHODS, MODELS
from .platform import UiApiClientPlatform


def summary_report(platform: UiApiClientPlatform) -> dict:
    return platform.summary()


def catalog_report() -> dict:
    return {"methods": list(METHODS), "models": list(MODELS),
            "error_kinds": list(ERROR_KINDS),
            "endpoints": dict(ENDPOINTS),
            "frontend_files": list(FRONTEND_FILES), "cost": 0.0}
