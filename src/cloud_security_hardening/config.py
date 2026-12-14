"""Cloud security hardening baseline config (issue #130). Stdlib, cost 0."""
from __future__ import annotations
import os
from dataclasses import dataclass

ENVIRONMENTS = ("development", "testing", "staging", "production")
STRICT_ENVIRONMENTS = ("staging", "production")
ZONES = ("edge", "application", "data", "management", "observability")
SERVICE_KINDS = ("api", "ui", "database", "storage", "cache", "registry",
                 "observability", "secrets", "internal")
PRIVATE_ONLY_KINDS = ("database", "storage", "cache", "registry",
                      "observability", "secrets", "internal")
PRINCIPAL_TYPES = ("human", "service", "workload", "cicd", "runtime",
                   "admin", "developer")
CONTROL_CATEGORIES = (
    "infrastructure_scan", "configuration_scan", "secret_scan",
    "vulnerability_scan", "dependency_scan", "image_scan",
    "container_runtime", "suspicious_access_monitoring",
    "failed_auth_monitoring", "privilege_escalation_monitoring",
    "emergency_access", "credential_compromise", "secret_compromise",
    "infrastructure_compromise", "backup_security", "audit_trail",
)
CONTROL_STATUSES = ("implemented", "defined", "not_applicable")

@dataclass(frozen=True)
class CloudSecurityConfig:
    enabled: bool = True
    evidence_max_age_days: float = 90.0
    max_admin_session_hours: float = 4.0
    max_rotation_days: float = 90.0
    store_path: str = "data/cloud-security-hardening/baseline.jsonl"
    cost_usd: float = 0.0

    @classmethod
    def from_env(cls):
        def b(name, default):
            v = os.getenv(name)
            return default if v is None else v.strip().lower() in ("1", "true", "yes", "on")
        return cls(
            enabled=b("LLM_CLOUD_SECURITY_ENABLED", True),
            evidence_max_age_days=max(1.0, float(os.getenv(
                "LLM_CLOUD_SECURITY_EVIDENCE_MAX_AGE_DAYS", "90"))),
            max_admin_session_hours=max(0.25, float(os.getenv(
                "LLM_CLOUD_SECURITY_MAX_ADMIN_SESSION_HOURS", "4"))),
            max_rotation_days=max(1.0, float(os.getenv(
                "LLM_CLOUD_SECURITY_MAX_ROTATION_DAYS", "90"))),
            store_path=os.getenv("LLM_CLOUD_SECURITY_STORE", cls.store_path),
        )
