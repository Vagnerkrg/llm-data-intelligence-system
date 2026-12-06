"""Tests for observability backup and restore (issue #159)."""

import json

import pytest

from src.observability.domain.enums import ExecutionStatus
from src.observability.domain.models import ExecutionTrace
from src.observability.services.backup import (
    backup_file,
    export_traces,
    import_traces,
)


class FakeRepository:
    """In-memory stand-in for the observability repository."""

    def __init__(self):
        self.traces = {}

    def list_traces(self, limit=None):
        return list(self.traces.values())

    def save_trace(self, trace):
        self.traces[trace.execution_id] = trace
        return trace

    def get_trace(self, execution_id):
        return self.traces.get(execution_id)

    def exists(self, execution_id):
        return execution_id in self.traces

    def delete_trace(self, execution_id):
        return self.traces.pop(execution_id, None) is not None


def _trace(execution_id):
    return ExecutionTrace(
        execution_id=execution_id,
        status=ExecutionStatus.COMPLETED,
    )


def test_export_writes_one_json_line_per_trace(tmp_path):
    repo = FakeRepository()
    repo.save_trace(_trace("a"))
    repo.save_trace(_trace("b"))
    path = tmp_path / "backup.jsonl"
    report = export_traces(repo, path)
    assert report.exported == 2
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["execution_id"] == "a"


def test_import_restores_traces(tmp_path):
    repo = FakeRepository()
    repo.save_trace(_trace("a"))
    path = tmp_path / "backup.jsonl"
    export_traces(repo, path)

    restored = FakeRepository()
    report = import_traces(restored, path)
    assert report.exported == 1
    assert report.skipped == 0
    assert restored.exists("a")


def test_import_skips_traces_that_already_exist(tmp_path):
    repo = FakeRepository()
    repo.save_trace(_trace("a"))
    path = tmp_path / "backup.jsonl"
    export_traces(repo, path)

    report = import_traces(repo, path)
    assert report.exported == 0
    assert report.skipped == 1


def test_export_then_import_round_trips(tmp_path):
    repo = FakeRepository()
    for execution_id in ("a", "b", "c"):
        repo.save_trace(_trace(execution_id))
    path = tmp_path / "backup.jsonl"
    export_traces(repo, path)

    restored = FakeRepository()
    import_traces(restored, path)
    assert {t.execution_id for t in restored.list_traces()} == {
        "a",
        "b",
        "c",
    }


def test_import_raises_for_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        import_traces(FakeRepository(), tmp_path / "missing.jsonl")


def test_backup_file_copies_and_checksums(tmp_path):
    import hashlib

    src = tmp_path / "store.db"
    src.write_bytes(b"fake-store-bytes")
    dst = tmp_path / "store.db.bak"
    size, digest = backup_file(src, dst)
    assert size == len(b"fake-store-bytes")
    assert digest == hashlib.sha256(b"fake-store-bytes").hexdigest()
    assert dst.read_bytes() == b"fake-store-bytes"


def test_backup_file_raises_for_missing_source(tmp_path):
    with pytest.raises(FileNotFoundError):
        backup_file(tmp_path / "missing.db", tmp_path / "out.db")
