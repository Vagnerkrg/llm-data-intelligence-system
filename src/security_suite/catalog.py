"""Required security scenarios (issue #99), mirroring its completion
criteria. A scenario is only ever "passed" by declared evidence from an
actual test run; nothing here runs or invents results."""
from __future__ import annotations

# area -> scenario ids that must pass for the suite gate to be ready.
REQUIRED_SCENARIOS = {
    "authentication": (
        "authentication", "authentication_failures",
    ),
    "authorization": (
        "authorization", "access_control", "deny_by_default",
        "least_privilege",
    ),
    "input_security": (
        "api_input_security", "malformed_input", "oversized_payload",
        "invalid_types", "invalid_values", "nested_payloads", "unicode",
    ),
    "secrets": (
        "secrets_management", "hardcoded_secret_detection",
        "secret_leakage", "configuration_security", "missing_secrets",
    ),
    "data_protection": (
        "data_protection", "sensitive_data_leakage", "log_sanitization",
        "trace_sanitization", "api_response_sanitization",
        "error_sanitization",
    ),
    "audit_trail": (
        "audit_trail", "audit_correlation", "audit_access_control",
        "audit_data_protection",
    ),
    "governance": (
        "tool_governance", "cognitive_governance", "evolution_governance",
        "policy_evaluation", "forbidden_operations",
        "high_risk_operations", "approval_policies", "governance_bypass",
    ),
    "integration": (
        "security_event_generation", "security_failure_handling",
        "dependency_injection", "api_security_integration",
        "observability_security", "regression", "full_suite",
        "no_boundary_bypass", "no_secret_exposed",
        "no_sensitive_data_exposed",
    ),
}

ALL_SCENARIOS = tuple(
    scenario for scenarios in REQUIRED_SCENARIOS.values()
    for scenario in scenarios)
