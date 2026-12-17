"""Reports for the Authentication & Authorization UI gate (#104)."""
from __future__ import annotations

from .catalog import AUTH_MODES, AUTH_STATUSES, FRONTEND_FILES, ROUTE_SCOPES
from .platform import UiAuthPlatform


def summary_report(platform: UiAuthPlatform) -> dict:
    return platform.summary()


def catalog_report() -> dict:
    return {"auth_modes": list(AUTH_MODES),
            "auth_statuses": list(AUTH_STATUSES),
            "route_scopes": dict(ROUTE_SCOPES),
            "frontend_files": list(FRONTEND_FILES), "cost": 0.0}
