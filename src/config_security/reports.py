"""Reports for config security (issue #95); metadata only, no values."""
from __future__ import annotations

from .platform import ConfigSecurityPlatform


def summary_report(platform: ConfigSecurityPlatform) -> dict:
    return {"report": "config-security-summary", **platform.summary()}
