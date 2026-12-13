"""Execution-history listing core (issue #217)."""

from src.history.executions import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    STATUSES,
    ExecutionRecord,
    list_executions,
)

__all__ = [
    "DEFAULT_PAGE_SIZE",
    "MAX_PAGE_SIZE",
    "STATUSES",
    "ExecutionRecord",
    "list_executions",
]
