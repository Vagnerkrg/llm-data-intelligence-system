"""Log shipper: consume JSON-lines logs and forward them.

V1.32 — Cloud & Deployment (ADR-019-004, issue #159).

This is the consumer the deployment notifications were written
for: structured events go to the ``llm.deployment`` logger as one
JSON object per line, and this shipper reads those lines back,
validates them, redacts secrets at every depth, keeps the
correlation fields (``execution_id``, ``trace_id``,
``correlation_id``) untouched, and forwards the record to a sink.

Sinks are callables that take one record dict. The default sink
writes JSONL to a file; tests use an in-memory list sink. There is
no provider integration here: a provider sink is a new callable,
not a change to the shipper. Malformed lines are counted as
dropped, never fatal — a shipper that crashes on one bad line
ships nothing.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional

from src.config.runtime import is_sensitive_key

Sink = Callable[[Dict[str, Any]], None]

CORRELATION_FIELDS = ("execution_id", "trace_id", "correlation_id")


@dataclass(frozen=True)
class ShipReport:
    """The result of one shipping pass."""

    shipped: int
    dropped: int
    redacted: int


def redact_record(record: Dict[str, Any]) -> tuple[Dict[str, Any], int]:
    """Return a copy of the record with secrets redacted.

    Redaction applies at every depth: a sensitive key anywhere in
    the record becomes ``***``. The count is the number of values
    replaced.
    """
    redacted = 0

    def _redact(value: Any) -> Any:
        nonlocal redacted
        if isinstance(value, dict):
            out: Dict[str, Any] = {}
            for key, item in value.items():
                if is_sensitive_key(str(key)):
                    out[str(key)] = "***"
                    redacted += 1
                else:
                    out[str(key)] = _redact(item)
            return out
        if isinstance(value, list):
            return [_redact(item) for item in value]
        return value

    return _redact(record), redacted


class ListSink:
    """In-memory sink for tests and dry runs."""

    def __init__(self) -> None:
        self.records: List[Dict[str, Any]] = []

    def __call__(self, record: Dict[str, Any]) -> None:
        self.records.append(record)


class FileSink:
    """Append records as JSONL to a file."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def __call__(self, record: Dict[str, Any]) -> None:
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


class LogShipper:
    """Validate, redact and forward JSON-lines log records."""

    def ship_lines(
        self,
        lines: Iterable[str],
        sink: Sink,
    ) -> ShipReport:
        """Ship one iterable of log lines to the sink."""
        shipped = 0
        dropped = 0
        redacted = 0
        for line in lines:
            text = line.strip()
            if not text:
                continue
            try:
                record = json.loads(text)
            except ValueError:
                dropped += 1
                continue
            if not isinstance(record, dict):
                dropped += 1
                continue
            clean, count = redact_record(record)
            redacted += count
            clean["shipped_at"] = datetime.now(timezone.utc).isoformat()
            sink(clean)
            shipped += 1
        return ShipReport(
            shipped=shipped,
            dropped=dropped,
            redacted=redacted,
        )

    def ship_file(
        self,
        path: str | Path,
        sink: Sink,
        *,
        max_lines: Optional[int] = None,
    ) -> ShipReport:
        """Ship the lines of one JSONL log file to the sink."""
        target = Path(path)
        if not target.exists():
            raise FileNotFoundError(f"log file not found: {target}")
        lines = target.read_text(encoding="utf-8").splitlines()
        if max_lines is not None:
            lines = lines[:max_lines]
        return self.ship_lines(lines, sink)
