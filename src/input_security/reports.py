"""Reports for input security (issue #94). Limits only, no content."""
from __future__ import annotations

from dataclasses import asdict

from src.input_security.config import DISCLAIMER, InputSecurityConfig


def summary_report(config: InputSecurityConfig | None = None) -> dict:
    config = config or InputSecurityConfig.from_env()
    return {
        "limits": asdict(config),
        "enforced_before": "routing_and_schema_validation",
        "json_validation": "size_malformed_structure_unicode",
        "error_envelope": "sanitized_code_only",
        "disclaimer": DISCLAIMER,
    }
