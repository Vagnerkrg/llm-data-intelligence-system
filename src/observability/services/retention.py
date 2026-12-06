"""Retention policies and enforcement.

V1.32 — Cloud & Deployment (ADR-019-004, issue #159).

Every signal has a retention window (days). Enforcement deletes
what is older than the window and reports what it deleted, per
signal. Traces are the unit of enforcement in the repository:
events, metrics and errors live inside their trace, so deleting
an expired trace deletes its signals with it. Log and audit
records live in JSONL files, so the same module prunes them by
the timestamp embedded in each line.

Defaults are deliberately boring and local: nothing is archived
to a provider (that needs a provider and a budget — out of scope);
expired data is deleted, and the deletion is counted, not silent.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

from src.observability.services.config import ObservabilityConfig


@dataclass(frozen=True)
class RetentionPolicy:
    """One retention window for one signal."""

    signal: str
    retention_days: int


def default_retention_policies(
    config: Optional[ObservabilityConfig] = None,
) -> List[RetentionPolicy]:
    """Return the default retention catalog (issue #159)."""
    cfg = config or ObservabilityConfig()
    return [
        RetentionPolicy(signal, cfg.retention_days[signal])
        for signal in ("logs", "metrics", "traces", "alerts", "audit")
    ]


def _cutoff(retention_days: int, now: datetime) -> datetime:
    """Return the oldest timestamp still inside the window."""
    if retention_days < 0:
        raise ValueError("retention_days cannot be negative.")
    return now - timedelta(days=retention_days)


class RetentionEnforcer:
    """Delete expired observability data and report it."""

    def __init__(
        self,
        policies: Optional[List[RetentionPolicy]] = None,
        config: Optional[ObservabilityConfig] = None,
    ) -> None:
        catalog = (
            policies
            if policies is not None
            else default_retention_policies(config)
        )
        self.policies: Dict[str, int] = {
            policy.signal: policy.retention_days for policy in catalog
        }

    def enforce_traces(
        self,
        repository,
        now: Optional[datetime] = None,
    ) -> Dict[str, int]:
        """Delete expired traces (with their events and metrics).

        A trace is expired when it finished before the traces
        cutoff. Unfinished traces are never deleted: an execution
        in flight is not expired data.
        """
        moment = now or datetime.now(timezone.utc)
        cutoff = _cutoff(self.policies["traces"], moment)
        deleted_traces = 0
        deleted_events = 0
        deleted_metrics = 0
        for trace in repository.list_traces():
            if trace.finished_at is None:
                continue
            finished = trace.finished_at
            if finished.tzinfo is None:
                finished = finished.replace(tzinfo=timezone.utc)
            if finished >= cutoff:
                continue
            deleted_events += len(trace.events)
            deleted_metrics += len(trace.metrics)
            if repository.delete_trace(trace.execution_id):
                deleted_traces += 1
        return {
            "traces": deleted_traces,
            "events": deleted_events,
            "metrics": deleted_metrics,
        }

    def prune_log_file(
        self,
        path: str | Path,
        signal: str,
        now: Optional[datetime] = None,
    ) -> Dict[str, int]:
        """Drop JSONL lines older than the signal window.

        Lines without a parseable ``timestamp`` field are kept:
        retention never deletes what it cannot date.
        """
        if signal not in self.policies:
            raise ValueError(f"unknown retention signal {signal!r}.")
        moment = now or datetime.now(timezone.utc)
        cutoff = _cutoff(self.policies[signal], moment)
        target = Path(path)
        if not target.exists():
            return {"kept": 0, "deleted": 0}
        kept: List[str] = []
        deleted = 0
        for line in target.read_text(encoding="utf-8").splitlines():
            stamp = _line_timestamp(line)
            if stamp is not None and stamp < cutoff:
                deleted += 1
                continue
            kept.append(line)
        target.write_text(
            "\n".join(kept) + ("\n" if kept else ""),
            encoding="utf-8",
        )
        return {"kept": len(kept), "deleted": deleted}


def _line_timestamp(line: str) -> Optional[datetime]:
    """Parse the ``timestamp`` field of one JSONL line."""
    try:
        payload = json.loads(line)
    except (ValueError, TypeError):
        return None
    if not isinstance(payload, dict):
        return None
    raw = payload.get("timestamp")
    if not isinstance(raw, str):
        return None
    try:
        stamp = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp
