"""Observability backup and disaster recovery.

V1.32 — Cloud & Deployment (ADR-019-004, issue #159).

Backup here is local and explicit: export the observability
traces to a JSONL file (one trace per line, using the domain
serialization contract), and import them back into any repository
that honors the storage contract. A raw file copy with a checksum
covers the SQLite store file itself. There is no provider backup
service involved — the export file is the backup, and it can be
copied anywhere (object storage, a second disk, a second host)
without this module knowing about it.

Restore is additive and idempotent per execution id: importing a
trace that already exists skips it instead of duplicating it.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Tuple

from src.observability.domain.models import ExecutionTrace


@dataclass(frozen=True)
class ExportReport:
    """The result of one export or import pass."""

    exported: int
    skipped: int


def export_traces(repository, path: str | Path) -> ExportReport:
    """Write every trace in the repository to a JSONL file."""
    target = Path(path)
    traces = repository.list_traces()
    with target.open("w", encoding="utf-8") as handle:
        for trace in traces:
            handle.write(trace.to_json() + "\n")
    return ExportReport(exported=len(traces), skipped=0)


def import_traces(repository, path: str | Path) -> ExportReport:
    """Restore traces from a JSONL export file."""
    target = Path(path)
    if not target.exists():
        raise FileNotFoundError(f"backup file not found: {target}")
    imported = 0
    skipped = 0
    for line in target.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        trace = ExecutionTrace.from_json(line)
        if repository.exists(trace.execution_id):
            skipped += 1
            continue
        repository.save_trace(trace)
        imported += 1
    return ExportReport(exported=imported, skipped=skipped)


def backup_file(src: str | Path, dst: str | Path) -> Tuple[int, str]:
    """Copy one file and return its size and SHA-256 checksum."""
    source = Path(src)
    destination = Path(dst)
    if not source.exists():
        raise FileNotFoundError(f"file not found: {source}")
    shutil.copy2(source, destination)
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    return source.stat().st_size, digest
