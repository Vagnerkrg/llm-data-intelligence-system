"""Reference wiring for src/api/dependencies.py (integration step)."""
from __future__ import annotations

from src.service_comm.platform import ServiceCommPlatform

_platform: ServiceCommPlatform | None = None


def get_service_comm_platform() -> ServiceCommPlatform:
    global _platform
    if _platform is None:
        _platform = ServiceCommPlatform()
    return _platform
