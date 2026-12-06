"""Tests for retention policies (issue #159)."""

from datetime import datetime, timedelta, timezone

import pytest

from src.observability.domain.enums import ExecutionStatus
from src.observability.domain.models import ExecutionTrace
from src.observability.services.retention import (
    RetentionEnforcer,
    default_retention_policies,
)

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)


class FakeRepository:
    """In-memory stand-in for the observability repository."""

    def __init__(self, traces):
        self.traces = {trace.execution_id: trace for trace in traces}

    def list_traces(self, limit=None):
        return list(self.traces.values())

    def delete_trace(self, execution_id):
        return self.traces.pop(execution_id, None) is not None


def _trace(execution_id, finished_days_ago=None, with_signals=True):
    """Build a trace, optionally finished N days ago."""
    finished = None
    if finished_days_ago is not None:
        finished = NOW - timedelta(days=finished_days_ago)
    trace = ExecutionTrace(
        execution_id=execution_id,
        status=ExecutionStatus.COMPLETED,
        started_at=NOW - timedelta(days=(finished_days_ago or 0), hours=1),
        finished_at=finished,
    )
    if with_signals:
        trace.events.append(
            trace.events[0] if trace.events else _event(execution_id)
        )
    return trace


def _event(execution_id):
    from src.observability.domain.enums import EventType
    from src.observability.domain.models import ExecutionEvent

    return ExecutionEvent(
        execution_id=execution_id,
        event_type=EventType.EXECUTION_COMPLETED,
        timestamp=NOW,
        component="test",
    )


def test_default_policies_cover_all_signals():
    policies = default_retention_policies()
    assert {p.signal for p in policies} == {
        "logs",
        "metrics",
        "traces",
        "alerts",
        "audit",
    }
    by_signal = {p.signal: p.retention_days for p in policies}
    assert by_signal["traces"] == 30
    assert by_signal["audit"] == 365


def test_enforce_deletes_only_expired_finished_traces():
    old = _trace("old", finished_days_ago=40)
    recent = _trace("recent", finished_days_ago=5)
    running = _trace("running", finished_days_ago=None)
    repo = FakeRepository([old, recent, running])
    enforcer = RetentionEnforcer()
    report = enforcer.enforce_traces(repo, now=NOW)
    assert report["traces"] == 1
    assert "old" not in repo.traces
    assert "recent" in repo.traces
    assert "running" in repo.traces


def test_enforce_counts_embedded_events_and_metrics():
    from src.observability.domain.enums import MetricName, MetricType
    from src.observability.domain.models import ExecutionMetric

    old = _trace("old", finished_days_ago=40)
    old.metrics.append(
        ExecutionMetric(
            metric_name=MetricName.EXECUTIONS_TOTAL,
            value=1.0,
            unit="count",
            timestamp=NOW,
            execution_id="old",
            component="test",
            metric_type=MetricType.COUNT,
        )
    )
    repo = FakeRepository([old])
    report = RetentionEnforcer().enforce_traces(repo, now=NOW)
    assert report["traces"] == 1
    assert report["events"] == 1
    assert report["metrics"] == 1


def test_enforce_with_no_traces_reports_zero():
    repo = FakeRepository([])
    assert RetentionEnforcer().enforce_traces(repo, now=NOW) == {
        "traces": 0,
        "events": 0,
        "metrics": 0,
    }


def test_prune_log_file_keeps_recent_and_undated_lines(tmp_path):
    from src.observability.services.retention import RetentionEnforcer

    path = tmp_path / "app.log"
    old_stamp = (NOW - timedelta(days=40)).isoformat()
    new_stamp = (NOW - timedelta(days=2)).isoformat()
    path.write_text(
        "\n".join(
            [
                f'{{"timestamp": "{old_stamp}", "event": "old"}}',
                f'{{"timestamp": "{new_stamp}", "event": "new"}}',
                "not json at all",
                '{"event": "no timestamp"}',
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    report = RetentionEnforcer().prune_log_file(path, "logs", now=NOW)
    assert report == {"kept": 3, "deleted": 1}
    assert "old" not in path.read_text(encoding="utf-8")
    assert "new" in path.read_text(encoding="utf-8")


def test_prune_missing_file_reports_zero(tmp_path):
    report = RetentionEnforcer().prune_log_file(
        tmp_path / "missing.log", "logs", now=NOW
    )
    assert report == {"kept": 0, "deleted": 0}


def test_prune_unknown_signal_raises(tmp_path):
    with pytest.raises(ValueError):
        RetentionEnforcer().prune_log_file(
            tmp_path / "x.log", "nope", now=NOW
        )


def test_negative_retention_raises():
    from src.observability.services.retention import RetentionPolicy

    enforcer = RetentionEnforcer(
        policies=[RetentionPolicy(signal="traces", retention_days=-1)]
    )
    with pytest.raises(ValueError):
        enforcer.enforce_traces(FakeRepository([]), now=NOW)
