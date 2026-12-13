"""Lazy singleton for the networking platform (staging wiring)."""
from __future__ import annotations

from src.networking.platform import NetworkingPlatform

_platform: NetworkingPlatform | None = None


def get_networking_platform() -> NetworkingPlatform:
    global _platform
    if _platform is None:
        _platform = NetworkingPlatform()
    return _platform
