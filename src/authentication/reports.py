from __future__ import annotations

from .platform import AuthenticationBaselinePlatform


def build_report(kind: str, platform: AuthenticationBaselinePlatform) -> dict:
    if kind == "summary":
        return platform.dashboard()
    if kind == "gate":
        return platform.evaluate()
    raise ValueError(f"unknown report kind: {kind}")
