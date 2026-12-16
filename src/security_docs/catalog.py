"""Required documentation topics for issue #100 (Document Security &
Governance). Each topic must be declared with a document reference;
the gate never assumes a topic is documented."""
from __future__ import annotations

REQUIRED_TOPICS = {
    "architecture": (
        "security_governance_architecture", "security_boundaries",
        "layer_responsibilities", "threat_model",
    ),
    "identity_access": (
        "authentication", "authorization", "access_control",
        "access_policies",
    ),
    "input_configuration": (
        "input_security", "secrets_management",
        "configuration_security",
    ),
    "data": (
        "data_protection", "secure_logging",
        "sensitive_data_classification", "redaction_masking",
        "data_retention", "audit_retention",
    ),
    "audit_events": (
        "audit_trail", "governance_events", "security_events",
        "security_failure_handling",
    ),
    "governance": (
        "tool_governance", "cognitive_governance",
        "evolution_governance", "risk_levels", "governance_decisions",
        "security_policies", "tool_policies", "cognitive_policies",
        "evolution_policies",
    ),
    "integrations": (
        "api_integration", "agent_runtime_integration",
        "observability_integration", "memory_integration",
        "knowledge_integration", "cognitive_learning_integration",
        "autonomous_evolution_integration", "audit_trail_integration",
        "future_ui_requirements", "deployment_preparation",
    ),
    "artifacts": (
        "security_testing", "security_runbook", "openapi_updated",
        "readme_updated", "architecture_documentation_updated",
        "security_documentation_created", "roadmap_updated",
        "maturity_dashboard_updated", "engineering_checkpoint_updated",
    ),
}

ALL_TOPICS = tuple(
    topic for topics in REQUIRED_TOPICS.values() for topic in topics)

# Module documentation this consolidation indexes (issues #91-#99).
MODULE_DOCS = {
    "security_architecture": "docs/security-architecture/architecture.md",
    "authentication": "docs/authentication/architecture.md",
    "authorization": "docs/authorization/architecture.md",
    "input_security": "docs/input-security/architecture.md",
    "config_security": "docs/config-security/architecture.md",
    "data_protection": "docs/data-protection/architecture.md",
    "audit_trail": "docs/audit-trail/architecture.md",
    "governance": "docs/governance/architecture.md",
    "security_test_suite": "docs/security-test-suite/architecture.md",
    "consolidated": "docs/security-governance/architecture.md",
    "runbook": "docs/security-governance/runbook.md",
}
