"""Alert rules for cache, queue and workers (V1.32 #158).

Rules are declarative: each one names a signal, a threshold, a
severity, an owner and a runbook. :class:`AlertManager` evaluates a
platform snapshot against them and returns the alerts that fired.

Two evaluation styles exist, and the distinction is explicit:

- *level* rules read an absolute value from the snapshot (queue
  depth, DLQ size, hit rate) and fire whenever it crosses the
  threshold;
- *delta* rules read a counter that only grows (producer rejections,
  consumer errors) and fire when it grew since the last evaluation.

A rule never fires on missing data: a signal without enough samples
is "no data", not an alarm. A fired alert is suppressed for
``cooldown_seconds`` so one bad minute does not page every minute.

CPU alerting needs a sampling window (a rate, not a level) and is
documented as follow-up work with the #159 metrics pipeline; the
worker rules below cover what the snapshot actually carries.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

RUNBOOK_BASE = "docs/async-processing/operations.md"


@dataclass(frozen=True)
class AlertRule:
    """One declarative alert rule."""

    key: str
    name: str
    severity: str  # "warning" | "critical"
    threshold: float
    unit: str
    owner: str = "platform"
    runbook: str = RUNBOOK_BASE


@dataclass
class Alert:
    """A fired alert (never contains job payloads or secrets)."""

    rule_key: str
    severity: str
    subject: str
    message: str
    value: float | None
    threshold: float
    fingerprint: str
    fired_at: float = field(default_factory=time.time)

    def as_dict(self) -> dict:
        return {
            "rule_key": self.rule_key,
            "severity": self.severity,
            "subject": self.subject,
            "message": self.message,
            "value": self.value,
            "threshold": self.threshold,
            "fingerprint": self.fingerprint,
            "fired_at": self.fired_at,
        }


# ---------------------------------------------------------------------------
# Rule catalogue (thresholds are defaults; the platform may override them)
# ---------------------------------------------------------------------------

RULES: dict[str, AlertRule] = {
    "queue.depth.warning": AlertRule(
        "queue.depth.warning", "Queue depth high", "warning", 0.80, "ratio"
    ),
    "queue.depth.critical": AlertRule(
        "queue.depth.critical", "Queue depth critical", "critical", 0.95, "ratio"
    ),
    "queue.message_age.warning": AlertRule(
        "queue.message_age.warning",
        "Oldest message too old",
        "warning",
        300.0,
        "seconds",
    ),
    "queue.message_age.critical": AlertRule(
        "queue.message_age.critical",
        "Oldest message critically old",
        "critical",
        900.0,
        "seconds",
    ),
    "queue.dlq.warning": AlertRule(
        "queue.dlq.warning", "Dead-letter queue non-empty", "warning", 0.0, "jobs"
    ),
    "queue.dlq.critical": AlertRule(
        "queue.dlq.critical", "Dead-letter queue growing", "critical", 10.0, "jobs"
    ),
    "processing.failure_rate.warning": AlertRule(
        "processing.failure_rate.warning",
        "Processing failure rate high",
        "warning",
        0.05,
        "ratio",
    ),
    "processing.failure_rate.critical": AlertRule(
        "processing.failure_rate.critical",
        "Processing failure rate critical",
        "critical",
        0.20,
        "ratio",
    ),
    "processing.producer_rejected.warning": AlertRule(
        "processing.producer_rejected.warning",
        "Producer requests rejected (backpressure)",
        "warning",
        0.0,
        "events",
    ),
    "processing.consumer_errors.warning": AlertRule(
        "processing.consumer_errors.warning",
        "Consumer errors since last check",
        "warning",
        0.0,
        "events",
    ),
    "cache.hit_rate.warning": AlertRule(
        "cache.hit_rate.warning", "Cache hit rate low", "warning", 0.50, "ratio"
    ),
    "cache.hit_rate.critical": AlertRule(
        "cache.hit_rate.critical",
        "Cache hit rate critically low",
        "critical",
        0.20,
        "ratio",
    ),
    "cache.memory.warning": AlertRule(
        "cache.memory.warning", "Cache memory usage high", "warning", 0.80, "ratio"
    ),
    "cache.memory.critical": AlertRule(
        "cache.memory.critical",
        "Cache memory usage critical",
        "critical",
        0.95,
        "ratio",
    ),
    "cache.eviction_rate.warning": AlertRule(
        "cache.eviction_rate.warning",
        "Cache eviction rate high",
        "warning",
        0.01,
        "ratio",
    ),
    "cache.connection.critical": AlertRule(
        "cache.connection.critical",
        "Cache connection failed",
        "critical",
        0.0,
        "boolean",
    ),
    "worker.down.critical": AlertRule(
        "worker.down.critical", "Worker down", "critical", 0.0, "boolean"
    ),
    "worker.memory.warning": AlertRule(
        "worker.memory.warning", "Worker memory high", "warning", 1024.0, "MB"
    ),
    "worker.memory.critical": AlertRule(
        "worker.memory.critical",
        "Worker memory critically high",
        "critical",
        1536.0,
        "MB",
    ),
    "worker.latency.warning": AlertRule(
        "worker.latency.warning",
        "Worker job latency high (p95)",
        "warning",
        5.0,
        "seconds",
    ),
    "worker.latency.critical": AlertRule(
        "worker.latency.critical",
        "Worker job latency critical (p95)",
        "critical",
        30.0,
        "seconds",
    ),
    "worker.failure_rate.warning": AlertRule(
        "worker.failure_rate.warning",
        "Worker failure rate high",
        "warning",
        0.10,
        "ratio",
    ),
    "worker.failure_rate.critical": AlertRule(
        "worker.failure_rate.critical",
        "Worker failure rate critical",
        "critical",
        0.25,
        "ratio",
    ),
}

#: Minimum samples before a ratio rule may fire (fewer is "no data").
MIN_RATIO_SAMPLES = 10
MIN_HIT_RATE_SAMPLES = 100


def _ratio(part: float, whole: float) -> float | None:
    if whole <= 0:
        return None
    return part / whole


class AlertManager:
    """Evaluate snapshots against :data:`RULES`, with cooldown dedup."""

    def __init__(self, *, cooldown_seconds: float = 300.0) -> None:
        self.cooldown_seconds = cooldown_seconds
        self._last_fired: dict[str, float] = {}
        self._previous_counters: dict[str, float] = {}
        self.active: dict[str, Alert] = {}

    def evaluate(self, snapshot: dict) -> list[Alert]:
        """Return the alerts that fired on this snapshot (new or re-fired)."""
        now = time.time()
        fired: list[Alert] = []

        def fire(rule_key: str, subject: str, message: str, value: float | None) -> None:
            rule = RULES[rule_key]
            fingerprint = f"{rule_key}:{subject}"
            last = self._last_fired.get(fingerprint, 0.0)
            if now - last < self.cooldown_seconds:
                return
            self._last_fired[fingerprint] = now
            alert = Alert(
                rule_key=rule_key,
                severity=rule.severity,
                subject=subject,
                message=message,
                value=value,
                threshold=rule.threshold,
                fingerprint=fingerprint,
                fired_at=now,
            )
            self.active[fingerprint] = alert
            fired.append(alert)

        queues = snapshot.get("queues", {})
        for queue_name, depths in queues.items():
            max_depth = max(depths.get("max_depth", 0) or 0, 1)
            depth = depths.get("pending", 0) + depths.get("retrying", 0)
            ratio = depth / max_depth
            if ratio >= RULES["queue.depth.critical"].threshold:
                fire(
                    "queue.depth.critical",
                    queue_name,
                    f"queue {queue_name!r} depth {depth} is at "
                    f"{ratio:.0%} of its {max_depth} cap",
                    ratio,
                )
            elif ratio >= RULES["queue.depth.warning"].threshold:
                fire(
                    "queue.depth.warning",
                    queue_name,
                    f"queue {queue_name!r} depth {depth} is at "
                    f"{ratio:.0%} of its {max_depth} cap",
                    ratio,
                )
            age = depths.get("oldest_message_age_seconds")
            if age is not None:
                if age >= RULES["queue.message_age.critical"].threshold:
                    fire(
                        "queue.message_age.critical",
                        queue_name,
                        f"oldest message in {queue_name!r} is {age:.0f}s old",
                        age,
                    )
                elif age >= RULES["queue.message_age.warning"].threshold:
                    fire(
                        "queue.message_age.warning",
                        queue_name,
                        f"oldest message in {queue_name!r} is {age:.0f}s old",
                        age,
                    )
            dlq = depths.get("dead", 0)
            if dlq >= RULES["queue.dlq.critical"].threshold and dlq > 0:
                fire(
                    "queue.dlq.critical",
                    queue_name,
                    f"dead-letter queue for {queue_name!r} holds {dlq} jobs",
                    float(dlq),
                )
            elif dlq > RULES["queue.dlq.warning"].threshold:
                fire(
                    "queue.dlq.warning",
                    queue_name,
                    f"dead-letter queue for {queue_name!r} holds {dlq} jobs",
                    float(dlq),
                )

        processing = snapshot.get("processing", {})
        completed = processing.get("completed", 0)
        failed = processing.get("failed", 0)
        total = completed + failed
        if total >= MIN_RATIO_SAMPLES:
            rate = failed / total
            if rate >= RULES["processing.failure_rate.critical"].threshold:
                fire(
                    "processing.failure_rate.critical",
                    "platform",
                    f"processing failure rate is {rate:.1%} "
                    f"({failed}/{total} jobs)",
                    rate,
                )
            elif rate >= RULES["processing.failure_rate.warning"].threshold:
                fire(
                    "processing.failure_rate.warning",
                    "platform",
                    f"processing failure rate is {rate:.1%} "
                    f"({failed}/{total} jobs)",
                    rate,
                )
        rejected = processing.get("enqueue_rejected", 0)
        if self._delta("enqueue_rejected", rejected) > 0:
            fire(
                "processing.producer_rejected.warning",
                "platform",
                f"{rejected} producer requests were rejected by backpressure",
                float(rejected),
            )
        consumer_errors = processing.get("consumer_errors", 0)
        if self._delta("consumer_errors", consumer_errors) > 0:
            fire(
                "processing.consumer_errors.warning",
                "platform",
                f"{consumer_errors} consumer errors since the last check",
                float(consumer_errors),
            )

        cache = snapshot.get("cache", {})
        if cache.get("reachable") is False:
            fire(
                "cache.connection.critical",
                "cache",
                "cache backend is unreachable",
                None,
            )
        else:
            requests = cache.get("hits", 0) + cache.get("misses", 0)
            if requests >= MIN_HIT_RATE_SAMPLES:
                hit_rate = cache.get("hit_rate")
                if hit_rate is not None:
                    if hit_rate <= RULES["cache.hit_rate.critical"].threshold:
                        fire(
                            "cache.hit_rate.critical",
                            "cache",
                            f"cache hit rate is {hit_rate:.1%}",
                            hit_rate,
                        )
                    elif hit_rate <= RULES["cache.hit_rate.warning"].threshold:
                        fire(
                            "cache.hit_rate.warning",
                            "cache",
                            f"cache hit rate is {hit_rate:.1%}",
                            hit_rate,
                        )
            max_entries = cache.get("max_entries")
            entries = cache.get("entries")
            if (
                isinstance(max_entries, int)
                and max_entries > 0
                and isinstance(entries, int)
                and entries >= 0
            ):
                usage = entries / max_entries
                if usage >= RULES["cache.memory.critical"].threshold:
                    fire(
                        "cache.memory.critical",
                        "cache",
                        f"cache uses {entries}/{max_entries} entries",
                        usage,
                    )
                elif usage >= RULES["cache.memory.warning"].threshold:
                    fire(
                        "cache.memory.warning",
                        "cache",
                        f"cache uses {entries}/{max_entries} entries",
                        usage,
                    )
            evictions = cache.get("evictions", 0)
            sets = cache.get("sets", 0)
            if sets >= MIN_RATIO_SAMPLES:
                eviction_rate = evictions / sets
                if eviction_rate >= RULES["cache.eviction_rate.warning"].threshold:
                    fire(
                        "cache.eviction_rate.warning",
                        "cache",
                        f"cache eviction rate is {eviction_rate:.1%} "
                        f"({evictions}/{sets} sets)",
                        eviction_rate,
                    )

        workers = snapshot.get("workers", [])
        for worker in workers:
            worker_id = worker.get("worker_id", "worker")
            if worker.get("state") == "stopped":
                fire(
                    "worker.down.critical",
                    worker_id,
                    f"worker {worker_id} is stopped",
                    None,
                )
            rss_mb = worker.get("rss_mb")
            if isinstance(rss_mb, (int, float)):
                if rss_mb >= RULES["worker.memory.critical"].threshold:
                    fire(
                        "worker.memory.critical",
                        worker_id,
                        f"worker {worker_id} uses {rss_mb:.0f} MB RSS",
                        rss_mb,
                    )
                elif rss_mb >= RULES["worker.memory.warning"].threshold:
                    fire(
                        "worker.memory.warning",
                        worker_id,
                        f"worker {worker_id} uses {rss_mb:.0f} MB RSS",
                        rss_mb,
                    )
            processed = worker.get("jobs_processed", 0)
            worker_failed = worker.get("jobs_failed", 0)
            worker_total = processed + worker_failed
            if worker_total >= MIN_RATIO_SAMPLES:
                worker_rate = worker_failed / worker_total
                if worker_rate >= RULES["worker.failure_rate.critical"].threshold:
                    fire(
                        "worker.failure_rate.critical",
                        worker_id,
                        f"worker {worker_id} failure rate is {worker_rate:.1%}",
                        worker_rate,
                    )
                elif worker_rate >= RULES["worker.failure_rate.warning"].threshold:
                    fire(
                        "worker.failure_rate.warning",
                        worker_id,
                        f"worker {worker_id} failure rate is {worker_rate:.1%}",
                        worker_rate,
                    )

        latency = snapshot.get("processing", {}).get("latency_p95_seconds")
        samples = snapshot.get("processing", {}).get("latency_samples", 0)
        if latency is not None and samples >= MIN_RATIO_SAMPLES:
            if latency >= RULES["worker.latency.critical"].threshold:
                fire(
                    "worker.latency.critical",
                    "platform",
                    f"job latency p95 is {latency:.1f}s",
                    latency,
                )
            elif latency >= RULES["worker.latency.warning"].threshold:
                fire(
                    "worker.latency.warning",
                    "platform",
                    f"job latency p95 is {latency:.1f}s",
                    latency,
                )

        return fired

    def _delta(self, name: str, current: float) -> float:
        previous = self._previous_counters.get(name, current)
        self._previous_counters[name] = current
        return max(current - previous, 0.0)

    def active_alerts(self) -> list[dict]:
        return [alert.as_dict() for alert in self.active.values()]


__all__ = [
    "Alert",
    "AlertManager",
    "AlertRule",
    "MIN_HIT_RATE_SAMPLES",
    "MIN_RATIO_SAMPLES",
    "RULES",
    "RUNBOOK_BASE",
]
