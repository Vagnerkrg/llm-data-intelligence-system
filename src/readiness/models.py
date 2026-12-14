"""Readiness models: checks, evidence and waivers (V1.32 #163)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

# Provider-neutral default checklist. Each check needs fresh,
# operator/CI-declared evidence; absence of evidence is "unknown".
DEFAULT_CHECKS = (
    # id, category, severity, description
    ("config.strict_gate", "configuration", "blocker",
     "Strict runtime config gate passes (no placeholders, debug off)"),
    ("config.secrets_managed", "configuration", "blocker",
     "Secrets come from a managed store, never from the repo"),
    ("security.auth_enabled", "security", "blocker",
     "API authentication and scopes enabled"),
    ("security.rate_limit", "security", "major",
     "Rate limiting enabled on public endpoints"),
    ("security.dependency_scan", "security", "major",
     "Dependency vulnerability scan reviewed"),
    ("data.backup_exists", "data", "blocker",
     "Backup exists for persistent data"),
    ("data.restore_drill", "data", "blocker",
     "Restore drill executed successfully"),
    ("data.migrations_tested", "data", "major",
     "Migrations tested against a copy of production data"),
    ("observability.health_ready", "observability", "blocker",
     "Health and readiness endpoints respond"),
    ("observability.metrics_alerts", "observability", "major",
     "Metrics collected and alerts wired to an owner"),
    ("observability.logs_retention", "observability", "minor",
     "Log retention policy declared and applied"),
    ("performance.load_test", "performance", "major",
     "Load test executed within declared budgets"),
    ("performance.capacity_plan", "performance", "minor",
     "Capacity plan declared for expected traffic"),
    ("resilience.rollback_tested", "resilience", "blocker",
     "Rollback procedure tested"),
    ("resilience.failure_drill", "resilience", "major",
     "Failure drill (dependency loss) executed"),
    ("deployment.ci_green", "deployment", "blocker",
     "CI pipeline green on the release commit"),
    ("deployment.immutable_artifact", "deployment", "major",
     "Deploy uses an immutable, versioned artifact"),
    ("deployment.tls", "deployment", "blocker",
     "TLS enabled with a valid certificate"),
    ("operations.runbook", "operations", "major",
     "Runbook exists for the top failure modes"),
    ("operations.owner_oncall", "operations", "major",
     "Owner/on-call declared for incidents"),
    ("operations.cost_guardrails", "operations", "minor",
     "Cost budgets and guardrails declared"),
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Evidence:
    check_id: str
    status: str  # "pass" | "fail"
    environment: str = "development"
    source: str = ""       # e.g. "ci", "operator", "drill"
    detail: str = ""
    timestamp: str = field(default_factory=_now)

    def to_dict(self) -> dict:
        return dict(self.__dict__)


@dataclass
class Waiver:
    check_id: str
    reason: str
    owner: str
    expires_at: str        # ISO date/datetime; expired = invalid
    approved: bool = False
    environment: str = "production"
    timestamp: str = field(default_factory=_now)

    def to_dict(self) -> dict:
        return dict(self.__dict__)
