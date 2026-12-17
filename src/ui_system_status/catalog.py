"""Required topics for issue #114 (UI Observability & System Status
Dashboard). Each topic must be declared with an evidence reference;
the gate never assumes a topic is implemented or validated."""
from __future__ import annotations

REQUIRED_TOPICS = {
    "page": (
        "system_status_page", "system_health_summary",
        "component_status_list", "service_status_item",
        "health_indicator", "availability_indicator",
    ),
    "components": (
        "api_status", "agent_runtime_status",
        "cognitive_pipeline_status", "memory_status",
        "knowledge_status", "learning_status", "evolution_status",
        "database_status", "external_dependency_status",
    ),
    "states": (
        "overall_system_status", "component_status", "healthy_state",
        "degraded_state", "unavailable_state", "unknown_state",
        "maintenance_state", "loading_state", "error_state",
        "partial_status_state",
    ),
    "refresh": (
        "last_checked_timestamp", "manual_refresh",
        "automatic_refresh", "refresh_interval_configuration",
        "refresh_limits",
    ),
    "details": (
        "status_details", "incident_information",
        "version_information", "environment_information",
        "api_latency", "uptime", "execution_metrics_summary",
        "recent_failures_summary", "active_executions_summary",
        "observability_summary",
    ),
    "integration": (
        "api_client_integration", "api_ui_contract_integration",
        "authentication_integration", "authorization_integration",
        "permission_aware_metrics",
    ),
    "security": (
        "safe_metadata_rendering", "operational_data_sanitization",
        "infrastructure_data_protection", "secrets_protected",
        "credentials_protected", "internal_hostnames_protected",
    ),
    "ux": (
        "responsive_layout", "accessibility",
    ),
    "testing": (
        "unit_tests", "component_tests", "ui_api_integration_tests",
        "status_mapping_tests", "refresh_tests", "permission_tests",
        "error_state_tests", "sensitive_data_protection_tests",
        "accessibility_tests", "regression_tests",
    ),
}

ALL_TOPICS = tuple(
    topic for topics in REQUIRED_TOPICS.values() for topic in topics)
