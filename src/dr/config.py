"""Disaster recovery configuration (V1.32 #152).

Local, provider-neutral, stdlib only. RPO/RTO targets are
operator-declared: unset means "not declared", never invented.
No cloud API is called and destructive operations are never
performed automatically.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping

# Files that must never enter a backup (secrets stay out).
SECRET_NAME_PATTERNS = (".env", "credentials", "secret", ".pem", ".key",
                        "id_rsa", ".netrc")
SCENARIOS = ("database_outage", "api_outage", "infrastructure_outage",
             "provider_outage", "data_corruption", "regional_failure",
             "accidental_deletion", "deployment_failure",
             "security_incident")


@dataclass(frozen=True)
class DisasterRecoveryConfig:
    environment: str = "development"
    data_dir: str = "data/disaster_recovery"
    backup_dir: str = "data/backups"
    # Declared targets in hours; None = not declared by operator.
    rpo_target_hours: float | None = None
    rto_target_hours: float | None = None
    retention_days: int = 30
    # Restore into a non-empty target always needs explicit approval.
    restore_requires_approval: bool = True

    def to_dict(self) -> dict:
        return {"environment": self.environment, "data_dir": self.data_dir,
                "backup_dir": self.backup_dir,
                "rpo_target_hours": self.rpo_target_hours,
                "rto_target_hours": self.rto_target_hours,
                "retention_days": self.retention_days,
                "restore_requires_approval": self.restore_requires_approval,
                "cost": 0.0}

    @classmethod
    def from_env(cls, env: Mapping | None = None) -> "DisasterRecoveryConfig":
        env = os.environ if env is None else env
        def opt(key):
            v = env.get(key)
            try:
                return float(v) if v not in (None, "") else None
            except (TypeError, ValueError):
                return None
        return cls(
            environment=env.get("LLM_DR_ENVIRONMENT", "development"),
            data_dir=env.get("LLM_DR_DATA_DIR", "data/disaster_recovery"),
            backup_dir=env.get("LLM_DR_BACKUP_DIR", "data/backups"),
            rpo_target_hours=opt("LLM_DR_RPO_TARGET_HOURS"),
            rto_target_hours=opt("LLM_DR_RTO_TARGET_HOURS"),
        )
