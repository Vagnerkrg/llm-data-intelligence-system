"""Auditable usage metering per account (issue #198).

Append-only in-memory ledger: every usage event is recorded with a
monotonic sequence number and a SHA-256 hash chained to the previous
event, so tampering with history is detectable via ``verify_chain``.
Provider-neutral, stdlib only. Persistence is out of scope here.
"""

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Iterable, Optional


class UsageError(Exception):
    """Base error for usage metering."""


class InvalidUsageEventError(UsageError):
    """Raised when an event is malformed (empty ids/kind, bad quantity)."""


@dataclass(frozen=True)
class UsageEvent:
    sequence: int
    account_id: str
    user_id: Optional[str]
    kind: str  # e.g. "question", "file_upload", "file_bytes"
    quantity: int
    occurred_at: datetime
    metadata: dict
    previous_hash: str
    event_hash: str

    def payload(self) -> dict:
        return {
            "sequence": self.sequence,
            "account_id": self.account_id,
            "user_id": self.user_id,
            "kind": self.kind,
            "quantity": self.quantity,
            "occurred_at": self.occurred_at.isoformat(),
            "metadata": self.metadata,
            "previous_hash": self.previous_hash,
        }


def _hash_payload(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


GENESIS_HASH = "0" * 64


class UsageLedger:
    """Append-only, hash-chained usage ledger (in memory)."""

    def __init__(self, clock: Optional[Callable[[], datetime]] = None) -> None:
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._events: list[UsageEvent] = []
        self._lock = threading.Lock()

    def record(
        self,
        account_id: str,
        kind: str,
        quantity: int = 1,
        user_id: Optional[str] = None,
        metadata: Optional[dict] = None,
        occurred_at: Optional[datetime] = None,
    ) -> UsageEvent:
        if not account_id or not kind:
            raise InvalidUsageEventError("account_id and kind are required")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise InvalidUsageEventError("quantity must be a positive integer")
        with self._lock:
            previous = self._events[-1].event_hash if self._events else GENESIS_HASH
            event = UsageEvent(
                sequence=len(self._events) + 1,
                account_id=account_id,
                user_id=user_id,
                kind=kind,
                quantity=quantity,
                occurred_at=occurred_at or self._clock(),
                metadata=dict(metadata or {}),
                previous_hash=previous,
                event_hash="",
            )
            event = UsageEvent(
                **{**event.__dict__, "event_hash": _hash_payload(event.payload())}
            )
            self._events.append(event)
            return event

    def events(
        self,
        account_id: Optional[str] = None,
        kind: Optional[str] = None,
        since: Optional[datetime] = None,
        until: Optional[datetime] = None,
    ) -> list[UsageEvent]:
        result = []
        for event in self._events:
            if account_id is not None and event.account_id != account_id:
                continue
            if kind is not None and event.kind != kind:
                continue
            if since is not None and event.occurred_at < since:
                continue
            if until is not None and event.occurred_at >= until:
                continue
            result.append(event)
        return result

    def total(
        self,
        account_id: str,
        kind: str,
        since: Optional[datetime] = None,
        until: Optional[datetime] = None,
    ) -> int:
        return sum(
            e.quantity for e in self.events(account_id=account_id, kind=kind, since=since, until=until)
        )

    def monthly_total(self, account_id: str, kind: str, year: int, month: int) -> int:
        since = datetime(year, month, 1, tzinfo=timezone.utc)
        until = (
            datetime(year + 1, 1, 1, tzinfo=timezone.utc)
            if month == 12
            else datetime(year, month + 1, 1, tzinfo=timezone.utc)
        )
        return self.total(account_id, kind, since=since, until=until)

    def verify_chain(self, events: Optional[Iterable[UsageEvent]] = None) -> bool:
        chain = list(self._events if events is None else events)
        previous = GENESIS_HASH
        for expected_sequence, event in enumerate(chain, start=1):
            if event.sequence != expected_sequence:
                return False
            if event.previous_hash != previous:
                return False
            if event.event_hash != _hash_payload(event.payload()):
                return False
            previous = event.event_hash
        return True

    def __len__(self) -> int:
        return len(self._events)
