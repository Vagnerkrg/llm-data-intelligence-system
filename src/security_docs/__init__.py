"""Security & Governance documentation gate (issue #100)."""
from .catalog import ALL_TOPICS, MODULE_DOCS, REQUIRED_TOPICS
from .config import SecurityDocsConfig
from .platform import SecurityDocsPlatform

__all__ = ["ALL_TOPICS", "MODULE_DOCS", "REQUIRED_TOPICS",
           "SecurityDocsConfig", "SecurityDocsPlatform"]
