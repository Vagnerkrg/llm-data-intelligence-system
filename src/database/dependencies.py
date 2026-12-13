"""Reference dependency helper for integration."""
from __future__ import annotations

from src.database.platform import DatabasePlatform

_platform: DatabasePlatform | None = None


def get_database_platform() -> DatabasePlatform:
    global _platform
    if _platform is None:
        _platform = DatabasePlatform()
    return _platform
