"""Dependency health checks and readiness.

V1.32 — Cloud & Deployment (ADR-019-004, issue #159).

Readiness is the aggregate of dependency checks: the process
itself (CPU, memory, disk via psutil), the local storage, and any
dependency a caller registers — database, queue, cache, provider.
Checks are registered, never hard-coded, so issues #156 (managed
data), #157 and #158 (cache/queue) plug their own checks in later
without changing this module. A dependency that is not registered
is simply absent from the report, never reported as failed.

The readiness report is public by design (like GET /health):
it carries statuses only, never secrets or request data.
"""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional, Tuple

import psutil

CheckFn = Callable[[], Tuple[bool, str]]


@dataclass(frozen=True)
class DependencyStatus:
    """The health of one dependency."""

    name: str
    ok: bool
    detail: str
    checked_at: datetime


def process_resources_check() -> Tuple[bool, str]:
    """Check CPU, memory and disk usage of the host."""
    cpu = psutil.cpu_percent(interval=0.0)
    memory = psutil.virtual_memory().percent
    disk = psutil.disk_usage("/").percent
    ok = cpu < 95.0 and memory < 95.0 and disk < 95.0
    return ok, (
        f"cpu={cpu:.1f}% memory={memory:.1f}% disk={disk:.1f}%"
    )


def storage_check(path: Optional[str] = None) -> Tuple[bool, str]:
    """Check that a directory exists and is writable."""
    target = path or tempfile.gettempdir()
    try:
        probe = os.path.join(target, ".llm-health-probe")
        with open(probe, "w", encoding="utf-8") as handle:
            handle.write("ok")
        os.remove(probe)
    except OSError as exc:
        return False, f"{target} is not writable: {exc}"
    return True, f"{target} is writable"


class HealthChecker:
    """Registry of dependency checks with a readiness aggregate."""

    def __init__(self) -> None:
        self._checks: Dict[str, CheckFn] = {}

    def register(self, name: str, check: CheckFn) -> None:
        """Register (or replace) one dependency check."""
        if not name:
            raise ValueError("dependency name cannot be empty.")
        self._checks[name] = check

    def check(self, name: str) -> DependencyStatus:
        """Run one registered dependency check."""
        if name not in self._checks:
            raise ValueError(f"unknown dependency {name!r}.")
        ok, detail = self._checks[name]()
        return DependencyStatus(
            name=name,
            ok=ok,
            detail=detail,
            checked_at=datetime.now(timezone.utc),
        )

    def check_all(self) -> List[DependencyStatus]:
        """Run every registered check."""
        return [self.check(name) for name in sorted(self._checks)]

    def readiness(self) -> Dict[str, object]:
        """Aggregate every check into a readiness report."""
        statuses = self.check_all()
        ready = all(status.ok for status in statuses)
        return {
            "status": "ready" if ready else "degraded",
            "dependencies": [
                {
                    "name": status.name,
                    "ok": status.ok,
                    "detail": status.detail,
                }
                for status in statuses
            ],
        }

    def dependency_map(self) -> Dict[str, bool]:
        """Return dependency name -> ok, for alert evaluation."""
        return {
            status.name: status.ok for status in self.check_all()
        }


def default_health_checker() -> HealthChecker:
    """Build a checker with the built-in process and storage checks."""
    checker = HealthChecker()
    checker.register("process", process_resources_check)
    checker.register("storage", storage_check)
    return checker
