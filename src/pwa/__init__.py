"""App PWA (Fase 3). Decision: PWA first, stores later (issue #200)."""

from src.pwa.manifest import APP_TECHNOLOGY_DECISION, PwaConfig
from src.pwa.shell import Route, ShellConfig, state_view

__all__ = [
    "APP_TECHNOLOGY_DECISION",
    "PwaConfig",
    "Route",
    "ShellConfig",
    "state_view",
]
