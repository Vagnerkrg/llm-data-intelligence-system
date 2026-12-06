"""Tests for the log shipper (issue #159)."""

import json

import pytest

from src.observability.services.log_shipper import (
    FileSink,
    ListSink,
    LogShipper,
    redact_record,
)


def test_shipper_forwards_valid_json_lines():
    sink = ListSink()
    report = LogShipper().ship_lines(
        [
            '{"event": "a", "execution_id": "exec-1"}',
            '{"event": "b", "trace_id": "trace-1", "correlation_id": "corr-1"}',
        ],
        sink,
    )
    assert report.shipped == 2
    assert report.dropped == 0
    assert report.redacted == 0
    assert sink.records[0]["execution_id"] == "exec-1"
    assert sink.records[1]["correlation_id"] == "corr-1"
    assert "shipped_at" in sink.records[0]


def test_shipper_drops_malformed_and_non_object_lines():
    sink = ListSink()
    report = LogShipper().ship_lines(
        [
            "not json",
            "[1, 2, 3]",
            "",
            "   ",
            '{"event": "ok"}',
        ],
        sink,
    )
    assert report.shipped == 1
    assert report.dropped == 2


def test_shipper_redacts_secrets_at_every_depth():
    sink = ListSink()
    report = LogShipper().ship_lines(
        [
            json.dumps(
                {
                    "event": "auth",
                    "api_key": "secret-key",
                    "details": {
                        "password": "hunter2",
                        "token": "tok",
                        "safe": "keep me",
                    },
                }
            )
        ],
        sink,
    )
    assert report.redacted == 3
    record = sink.records[0]
    assert record["api_key"] == "***"
    assert record["details"]["password"] == "***"
    assert record["details"]["token"] == "***"
    assert record["details"]["safe"] == "keep me"


def test_redact_record_returns_copy_and_count():
    clean, count = redact_record(
        {"api_key": "x", "nested": {"secret": "y"}, "ok": 1}
    )
    assert count == 2
    assert clean == {"api_key": "***", "nested": {"secret": "***"}, "ok": 1}


def test_shipper_reads_a_file(tmp_path):
    path = tmp_path / "app.log"
    path.write_text(
        '{"event": "a"}\n{"event": "b"}\nbroken\n', encoding="utf-8"
    )
    sink = ListSink()
    report = LogShipper().ship_file(path, sink)
    assert report.shipped == 2
    assert report.dropped == 1


def test_shipper_respects_max_lines(tmp_path):
    path = tmp_path / "app.log"
    path.write_text(
        '{"event": "a"}\n{"event": "b"}\n{"event": "c"}\n',
        encoding="utf-8",
    )
    sink = ListSink()
    report = LogShipper().ship_file(path, sink, max_lines=2)
    assert report.shipped == 2


def test_shipper_raises_for_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        LogShipper().ship_file(tmp_path / "missing.log", ListSink())


def test_file_sink_appends_jsonl(tmp_path):
    path = tmp_path / "out.log"
    sink = FileSink(path)
    sink({"event": "a"})
    sink({"event": "b"})
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["event"] == "a"
