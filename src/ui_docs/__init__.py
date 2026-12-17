"""UI Architecture & UX documentation gate (issue #113)."""
from .catalog import ALL_TOPICS, MODULE_DOCS, REQUIRED_TOPICS
from .config import UiDocsConfig
from .platform import UiDocsPlatform

__all__ = ["ALL_TOPICS", "MODULE_DOCS", "REQUIRED_TOPICS",
           "UiDocsConfig", "UiDocsPlatform"]
