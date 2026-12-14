"""Lazy singleton helper, mirrored into src/api/dependencies.py
at integration time (see INTEGRACAO-PENDENTE.md)."""
from __future__ import annotations

from src.ha.platform import HAPlatform

_platform: HAPlatform | None = None


def get_ha_platform() -> HAPlatform:
    global _platform
    if _platform is None:
        _platform = HAPlatform()
    return _platform
