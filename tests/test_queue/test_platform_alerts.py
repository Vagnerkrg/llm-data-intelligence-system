"""Tests for alerts, reports, dashboard and the platform facade
(V1.32 #158)."""

from __future__ import annotations

import time

import pytest

from src.cache.config import QueueConfig
from src.queue.alerts import RULES, AlertManager
from src.queue.backpressure import BackpressureError
from src.queue.dashboard import async_dashboard
from src.queue.platform import AsyncProcessingPlatform
from src.queue.reports import build_report


def _platform_with_jobs():
    platform = AsyncProcessingPlatform.from_configs()
    for _ in range(2):
        platform.enqueue("noop", {}, queue="default")
    return platform


def _snapshot(**overrides):
    snapshot = {
        "queues": {},
        "processing": {
            "completed": 0,
            "failed": 0,
            "enqueue_rejected": 0,
            "consumer_errors": 0,
            "latency_p95_seconds": None,
            "latency_samples": 0,
        },
        "cache": {"reachable": True},
        "workers": [],
    }
    snapshot.update(overrides)
    return snapshot


def test_default_rules_cover_all_areas() -> None:
    assert len(RULES) == 23
    for key in (
        "queue.depth.warning",
        "queue.depth.critical",
        "queue.dlq.critical",
        "cache.hit_rate.warning",
        "worker.down.critical",
        "worker.latency.critical",
        "processing.consumer_errors.warning",
    ):
        assert key in RULES
    # every rule has an owner and a runbook
    assert all(rule.owner and rule.runbook for rule in RULES.values())


def test_alert_manager_level_rule_fires_and_cools_down() -> None:
    manager = AlertManager()
    snapshot = _snapshot(
        queues={
            "default": {
                "pending": 850,
                "retrying": 0,
                "max_depth": 1000,
                "dead": 0,
                "oldest_message_age_seconds": None,
            }
        }
    )
    fired = manager.evaluate(snapshot)
    assert {a.rule_key for a in fired} == {"queue.depth.warning"}
    # second evaluation inside the cooldown does not re-fire
    assert manager.evaluate(snapshot) == []
    # but a different severity still fires
    snapshot["queues"]["default"]["pending"] = 960
    fired = manager.evaluate(snapshot)
    assert {a.rule_key for a in fired} == {"queue.depth.critical"}


def test_alert_manager_no_data_never_fires() -> None:
    manager = AlertManager()
    assert manager.evaluate(_snapshot()) == []


def test_alert_manager_delta_rules() -> None:
    manager = AlertManager()
    base = _snapshot()
    assert manager.evaluate(base) == []  # first call sets the baseline
    base["processing"]["consumer_errors"] = 6
    fired = manager.evaluate(base)
    assert {a.rule_key for a in fired} == {
        "processing.consumer_errors.warning"
    }


def test_alert_manager_dlq_and_hit_rate() -> None:
    manager = AlertManager()
    snapshot = _snapshot(
        queues={
            "default": {
                "pending": 0,
                "retrying": 0,
                "max_depth": 1000,
                "dead": 3,
                "oldest_message_age_seconds": None,
            }
        },
        cache={
            "reachable": True,
            "hits": 40,
            "misses": 60,
            "hit_rate": 0.4,
            "max_entries": 100,
            "entries": 10,
            "evictions": 0,
            "sets": 0,
        },
    )
    fired = manager.evaluate(snapshot)
    assert {a.rule_key for a in fired} == {
        "queue.dlq.warning",
        "cache.hit_rate.warning",
    }


def test_build_report_all_kinds() -> None:
    platform = _platform_with_jobs()
    snapshot = platform.snapshot()
    for name in (
        "queue-health",
        "worker",
        "cache",
        "async-processing",
        "dlq",
        "capacity",
        "cost",
    ):
        report = build_report(name, snapshot)
        assert report["report"] == name
    with pytest.raises(ValueError):
        build_report("nope", snapshot)


def test_capacity_report_insufficient_data() -> None:
    platform = _platform_with_jobs()
    report = build_report("capacity", platform.snapshot())
    assert report["projection"]["status"] == "insufficient data"


def test_cost_report_is_local_accounting() -> None:
    platform = _platform_with_jobs()
    report = build_report("cost", platform.snapshot())
    assert report["pricing"]["currency"] == "USD"
    assert report["totals"]["total"] == 0.0
    assert report["pricing"]["unit_prices"]["cache_gb_month"] == 0.0


def test_dashboard_structure() -> None:
    platform = _platform_with_jobs()
    dashboard = async_dashboard(platform.snapshot())
    assert dashboard["queues"]["default"]["depth"] == 2
    assert dashboard["queue_depth"] == 2
    assert dashboard["worker_count"] == 1
    # no cache requests yet: hit rate reads as 0.0, not an invented value
    assert dashboard["cache_hit_rate"] == 0.0
    assert dashboard["processing_latency_seconds"]["p50"] is None


def test_platform_enqueue_rejects_unknown_job() -> None:
    platform = AsyncProcessingPlatform.from_configs()
    with pytest.raises(ValueError):
        platform.enqueue("mystery", {})


def test_platform_enqueue_and_health() -> None:
    platform = _platform_with_jobs()
    job_id = platform.enqueue("noop", {}, queue="default")
    assert job_id
    health = platform.health()
    assert health["status"] == "healthy"
    assert health["cache_backend"] == "memory"
    assert health["queue_backend"] == "memory"
    assert platform.snapshot()["queues"]["default"]["pending"] == 3
    platform.shutdown()


def test_platform_backpressure_rejects() -> None:
    platform = AsyncProcessingPlatform.from_configs(
        queue_config=QueueConfig(max_depth=1)
    )
    platform.enqueue("noop", {})
    with pytest.raises(BackpressureError):
        platform.enqueue("noop", {})


def test_platform_snapshot_summary() -> None:
    platform = _platform_with_jobs()
    snapshot = platform.snapshot()
    assert snapshot["queues"]["default"]["pending"] == 2
    assert snapshot["active_alerts"] == []
    assert snapshot["cache"]["namespace"] == "app"


def test_platform_workers_feed_latency_dashboard() -> None:
    platform = _platform_with_jobs()
    platform.start_workers()
    try:
        deadline = time.time() + 5
        while True:
            processing = platform.snapshot()["processing"]
            if processing["completed"] >= 2:
                break
            assert time.time() < deadline, "workers did not complete jobs"
            time.sleep(0.05)
    finally:
        platform.shutdown()
    dashboard = platform.dashboard()
    assert dashboard["processing_latency_seconds"]["samples"] == 2
    assert dashboard["processing_latency_seconds"]["p50"] is not None
    assert dashboard["jobs_completed"] == 2
