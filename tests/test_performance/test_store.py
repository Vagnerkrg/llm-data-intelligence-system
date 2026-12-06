"""Tests for run persistence (V1.32 #151)."""

from __future__ import annotations

from src.performance.harness import LoadRun
from src.performance.store import RunStore
from tests.test_performance.conftest import make_run


def test_store_append_and_load(tmp_path) -> None:
    store = RunStore(tmp_path)
    run = make_run()
    store.append(run)
    loaded = store.load_all()
    assert len(loaded) == 1
    assert loaded[0].run_id == run.run_id
    assert loaded[0].metrics.requests == run.metrics.requests
    assert len(loaded[0].samples) == len(run.samples)


def test_store_empty_when_missing(tmp_path) -> None:
    assert RunStore(tmp_path).load_all() == []
    assert RunStore(tmp_path).export_jsonl() == ""


def test_store_export_import_round_trip(tmp_path) -> None:
    source = RunStore(tmp_path / "a")
    target = RunStore(tmp_path / "b")
    source.append(make_run(run_id="run-0001"))
    source.append(make_run(run_id="run-0002"))
    document = source.export_jsonl()
    imported, skipped = target.import_jsonl(document)
    assert (imported, skipped) == (2, 0)
    # Idempotent: importing the same document again skips everything.
    imported, skipped = target.import_jsonl(document)
    assert (imported, skipped) == (0, 2)
    assert len(target.load_all()) == 2


def test_store_import_skips_corrupt_lines(tmp_path) -> None:
    store = RunStore(tmp_path)
    run = make_run()
    document = "not json\n" + _run_jsonl(run) + "\n"
    imported, skipped = store.import_jsonl(document)
    assert imported == 1
    assert skipped == 1


def test_store_load_skips_corrupt_lines(tmp_path) -> None:
    store = RunStore(tmp_path)
    store.append(make_run(run_id="run-0001"))
    path = store.path
    path.write_text(
        path.read_text(encoding="utf-8") + "garbage line\n",
        encoding="utf-8",
    )
    loaded = store.load_all()
    assert [run.run_id for run in loaded] == ["run-0001"]
    # The file heals: the corrupt line is gone after the load.
    assert "garbage" not in path.read_text(encoding="utf-8")


def test_store_retention_prunes_old_runs(tmp_path) -> None:
    store = RunStore(tmp_path)
    store.append(make_run(run_id="run-0001"))
    # The fixture run finished 2026-01-01: within 365 days of "now"
    # it is kept, within 1 day it is pruned.
    kept = store.load_all(retention_days=365)
    assert len(kept) == 1
    kept = store.load_all(retention_days=1)
    assert kept == []


def _run_jsonl(run) -> str:
    import json

    return json.dumps(run.to_full_dict(), sort_keys=True)
