"""Run persistence (V1.32 #151).

Load runs are stored as one JSON object per line (JSONL) under
the data directory, so a run can be reloaded, exported and
imported without a database. Writes are atomic (temp file +
rename) and reads skip corrupt lines instead of failing the
whole file — one bad line must not lose the history. Retention
prunes runs older than the configured number of days on load.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.performance.harness import LoadRun


def _parse_time(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


class RunStore:
    """JSONL storage for load runs."""

    def __init__(self, data_dir: str | Path) -> None:
        self._data_dir = Path(data_dir)
        self._file = self._data_dir / "runs.jsonl"

    @property
    def path(self) -> Path:
        """Storage file path."""
        return self._file

    def append(self, run: LoadRun) -> Path:
        """Append ``run`` to the store (atomic per line)."""
        self._file.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(run.to_full_dict(), sort_keys=True)
        temp_path = self._file.with_suffix(".jsonl.tmp")
        existing = self._file.read_text(encoding="utf-8") if self._file.exists() else ""
        temp_path.write_text(existing + line + "\n", encoding="utf-8")
        os.replace(temp_path, self._file)
        return self._file

    def load_all(self, *, retention_days: int | None = None) -> list[LoadRun]:
        """Load every run, oldest first (corrupt lines skipped).

        When ``retention_days`` is given, runs older than that are
        dropped from the result (and rewritten out of the file).
        """
        if not self._file.exists():
            return []
        runs: list[LoadRun] = []
        skipped = 0
        for line in self._file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                runs.append(LoadRun.from_full_dict(json.loads(line)))
            except (ValueError, KeyError, TypeError):
                skipped += 1
        if skipped:
            # Rewrite without the corrupt lines so the file heals.
            self._rewrite(runs)
        if retention_days is not None:
            cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
            kept = [
                run
                for run in runs
                if (_parse_time(run.finished_at) or cutoff) >= cutoff
            ]
            if len(kept) != len(runs):
                self._rewrite(kept)
            return kept
        return runs

    def _rewrite(self, runs: list[LoadRun]) -> None:
        temp_path = self._file.with_suffix(".jsonl.tmp")
        temp_path.write_text(
            "".join(
                json.dumps(run.to_full_dict(), sort_keys=True) + "\n" for run in runs
            ),
            encoding="utf-8",
        )
        os.replace(temp_path, self._file)

    def export_jsonl(self) -> str:
        """All stored runs as one JSONL document."""
        if not self._file.exists():
            return ""
        return self._file.read_text(encoding="utf-8")

    def import_jsonl(self, document: str) -> tuple[int, int]:
        """Import runs from a JSONL document.

        Returns ``(imported, skipped)``. Runs whose id already
        exists are skipped, so an import is idempotent.
        """
        existing = {run.run_id for run in self.load_all()}
        imported = 0
        skipped = 0
        for line in document.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                run = LoadRun.from_full_dict(json.loads(line))
            except (ValueError, KeyError, TypeError):
                skipped += 1
                continue
            if run.run_id in existing:
                skipped += 1
                continue
            self.append(run)
            existing.add(run.run_id)
            imported += 1
        return imported, skipped
