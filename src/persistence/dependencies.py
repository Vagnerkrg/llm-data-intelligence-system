"""Reference wiring for src/api/dependencies.py (integration step)."""
from __future__ import annotations

from src.persistence.platform import PersistencePlatform

_platform: PersistencePlatform | None = None


def get_persistence_platform() -> PersistencePlatform:
    global _platform
    if _platform is None:
        _platform = PersistencePlatform()
    return _platform
