"""Policy knobs and the required-gate catalog (issue #123).

The catalog mirrors the stages named in the issue: validation,
testing, security, build, package, publish, deploy, verify.
A gate only counts when it is declared blocking; an advisory gate
is reported as a finding, never silently treated as a pass.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

STAGES = ("validation", "testing", "security", "build",
          "package", "publish", "deploy", "verify")

# gate id -> stage
REQUIRED_GATES = {
    "lint": "validation",
    "format_check": "validation",
    "type_check": "validation",
    "unit_tests": "testing",
    "integration_tests": "testing",
    "api_tests": "testing",
    "contract_tests": "testing",
    "security_checks": "security",
    "dependency_audit": "security",
    "secret_scanning": "security",
    "container_scanning": "security",
    "docker_build": "build",
    "image_validation": "build",
    "image_tagging_immutable": "package",
    "registry_publish": "publish",
    "staging_deploy": "deploy",
    "production_approval": "deploy",
    "rollback_strategy": "deploy",
    "health_check_verify": "verify",
    "coverage_report": "verify",
    "failure_notification": "verify",
}

GATE_MODES = ("blocking", "advisory", "absent")
SECRET_FIELD_HINTS = ("secret_value", "password", "passwd", "token_value",
                      "api_key_value", "credential_value")


@dataclass(frozen=True)
class CicdConfig:
    store_path: str = "data/cicd_gates_audit.jsonl"
    # Advisory gates block the verdict unless explicitly waived in config.
    allow_advisory_gates: bool = False
    max_jobs: int = 64

    def __post_init__(self):
        if self.max_jobs < 1:
            raise ValueError("max_jobs must be >= 1")

    @classmethod
    def from_env(cls):
        return cls(
            store_path=os.getenv("LLM_CICD_STORE_PATH", cls.store_path),
            allow_advisory_gates=os.getenv(
                "LLM_CICD_ALLOW_ADVISORY", "false").lower() in ("1", "true", "yes"),
            max_jobs=int(os.getenv("LLM_CICD_MAX_JOBS", cls.max_jobs)),
        )
