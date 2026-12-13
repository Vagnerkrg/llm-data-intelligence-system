"""Execution-history listing core (issue #217).

Known UI gap: the API could fetch one execution by id
(GET /api/v1/executions/{execution_id}) but had no way to list a
user's executions/history. This module is the provider-neutral,
stdlib-only core behind GET /api/v1/executions: it lists only the
caller's own executions (personal or corporate account), newest
first, with status filtering and cursor pagination. Summary rows
never carry question/answer bodies, file contents or secrets --
only metadata the history screen needs.
"""

from __future__ import annotations

from dataclasses import dataclass

STATUSES = ("queued", "running", "completed", "failed")
MAX_PAGE_SIZE = 100
DEFAULT_PAGE_SIZE = 20


@dataclass(frozen=True)
class ExecutionRecord:
    execution_id: str
    account_id: str
    status: str
    created_at: str  # ISO-8601, lexicographically sortable
    finished_at: str | None = None
    dataset_name: str | None = None
    question_preview: str = ""
    has_sources: bool = False

    def summary(self) -> dict:
        """Metadata-only row for the history screen (no bodies/secrets)."""
        return {
            "execution_id": self.execution_id,
            "status": self.status,
            "created_at": self.created_at,
            "finished_at": self.finished_at,
            "dataset_name": self.dataset_name,
            "question_preview": self.question_preview[:120],
            "has_sources": self.has_sources,
        }


def list_executions(
    records: list[ExecutionRecord],
    *,
    account_id: str,
    status: str | None = None,
    page_size: int = DEFAULT_PAGE_SIZE,
    cursor: str | None = None,
) -> dict:
    """List one account's executions, newest first, cursor-paginated.

    The cursor is the execution_id of the last row of the previous
    page. Other accounts' records are never returned, and an unknown
    status or page size is rejected instead of silently widening.
    """
    if not account_id:
        raise ValueError("account_id is required")
    if status is not None and status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    if not 1 <= page_size <= MAX_PAGE_SIZE:
        raise ValueError(f"page_size must be between 1 and {MAX_PAGE_SIZE}")

    mine = [r for r in records if r.account_id == account_id]
    if status is not None:
        mine = [r for r in mine if r.status == status]
    mine.sort(key=lambda r: (r.created_at, r.execution_id), reverse=True)

    if cursor is not None:
        ids = [r.execution_id for r in mine]
        if cursor not in ids:
            raise ValueError("cursor not found for this account/filter")
        mine = mine[ids.index(cursor) + 1 :]

    page = mine[:page_size]
    next_cursor = page[-1].execution_id if len(mine) > page_size else None
    return {
        "items": [r.summary() for r in page],
        "count": len(page),
        "next_cursor": next_cursor,
    }
