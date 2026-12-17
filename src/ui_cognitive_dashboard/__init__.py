"""Cognitive Dashboard gate (issue #116)."""
from .catalog import ALL_TOPICS, REQUIRED_TOPICS
from .config import UiCognitiveDashboardConfig
from .platform import UiCognitiveDashboardPlatform

__all__ = ["ALL_TOPICS", "REQUIRED_TOPICS",
           "UiCognitiveDashboardConfig", "UiCognitiveDashboardPlatform"]
