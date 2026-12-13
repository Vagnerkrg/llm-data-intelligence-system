"""Bench and clean-PC validation of the on-premise package (issue #211).

Stdlib/provider-neutral model of the validation gate before the
package is offered to a client. Two environments are required, per
the approved plan and the 2026-12-13 alignment audit:

- ``bench_lab_server``: the official lab bench (Moto G7, server
  only), whose automatic boot was validated on 2026-12-12;
- ``clean_pc``: a clean PC, validating as a user would -- including
  teaching Vagner to clone/run the product on his own machine.

A check only counts as passed with recorded evidence (what was run
and what was observed). The gate never passes with a missing or
failed required check, and no access detail (address, port, user,
path, secret value) may be recorded as evidence.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

VALIDATION_ENVIRONMENTS = ("bench_lab_server", "clean_pc")

# Required checks per environment. Boot auto-start is bench-specific;
# clone/run-as-user is clean-PC-specific; the rest apply to both.
REQUIRED_CHECKS = {
    "bench_lab_server": (
        "package_installs",
        "boot_auto_start",
        "health_ok",
        "local_database_persists",
        "session_cache_cleared_on_close",
        "license_activation",
        "update_with_backup",
    ),
    "clean_pc": (
        "clone_and_run_as_user",
        "package_installs",
        "health_ok",
        "local_database_persists",
        "session_cache_cleared_on_close",
        "license_activation",
        "update_with_backup",
    ),
}

CHECK_STATES = ("pending", "passed", "failed")

# Evidence must never carry access details or secret values.
_FORBIDDEN_EVIDENCE = re.compile(
    r"(\b\d{1,3}(?:\.\d{1,3}){3}\b|password|secret|token|api[_-]?key)",
    re.IGNORECASE,
)


@dataclass
class ValidationRun:
    """One validation pass of the package in one environment."""

    environment: str
    package_version: str
    results: dict[str, str] = field(default_factory=dict)
    evidence: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.environment not in VALIDATION_ENVIRONMENTS:
            raise ValueError("unknown_validation_environment")
        if not self.package_version.strip():
            raise ValueError("package_version_required")
        for check, state in self.results.items():
            self._validate(check, state)

    def _validate(self, check: str, state: str) -> None:
        if check not in REQUIRED_CHECKS[self.environment]:
            raise ValueError("unknown_check_for_environment")
        if state not in CHECK_STATES:
            raise ValueError("unknown_check_state")

    def record(self, check: str, state: str, evidence: str = "") -> None:
        """Record a check result; passing requires clean evidence."""
        self._validate(check, state)
        if state == "passed":
            if not evidence.strip():
                raise ValueError("evidence_required_to_pass")
            if _FORBIDDEN_EVIDENCE.search(evidence):
                raise ValueError("evidence_must_not_carry_access_details")
            self.evidence[check] = evidence.strip()
        self.results[check] = state

    @property
    def required_checks(self) -> tuple[str, ...]:
        return REQUIRED_CHECKS[self.environment]

    @property
    def missing_checks(self) -> tuple[str, ...]:
        return tuple(
            check
            for check in self.required_checks
            if self.results.get(check) != "passed"
        )

    @property
    def failed_checks(self) -> tuple[str, ...]:
        return tuple(
            check
            for check in self.required_checks
            if self.results.get(check) == "failed"
        )

    @property
    def passed(self) -> bool:
        return not self.missing_checks


def validation_gate(runs: tuple[ValidationRun, ...]) -> dict:
    """Gate: every required environment must pass on the same version."""
    by_environment = {run.environment: run for run in runs}
    missing_environments = tuple(
        env for env in VALIDATION_ENVIRONMENTS if env not in by_environment
    )
    versions = {run.package_version for run in runs}
    same_version = len(versions) <= 1
    ready = (
        not missing_environments
        and same_version
        and all(run.passed for run in runs)
    )
    return {
        "ready": ready,
        "missing_environments": missing_environments,
        "same_version": same_version,
        "environments": {
            env: {
                "passed": run.passed,
                "missing_checks": run.missing_checks,
                "failed_checks": run.failed_checks,
            }
            for env, run in by_environment.items()
        },
    }
