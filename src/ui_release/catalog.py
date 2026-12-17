"""Required topics for issue #118 (UI Release Readiness & Hardening).

Each topic must be declared with an evidence reference; the gate
never assumes a review happened, a test passed or a build exists.
"""
from __future__ import annotations

REQUIRED_TOPICS = {
    "reviews": (
        "code_review", "architecture_review", "component_boundaries_review",
        "state_management_review", "api_client_review",
        "authentication_review", "authorization_review",
        "error_handling_review", "loading_states_review",
        "empty_states_review", "unavailable_states_review",
        "responsive_behavior_review", "accessibility_review",
        "sensitive_data_handling_review", "frontend_configuration_review",
        "environment_configuration_review", "secret_handling_validation",
        "security_review",
    ),
    "quality_pipeline": (
        "lint_passing", "formatter_passing", "type_checking",
        "unit_tests_passing", "component_tests_passing",
        "integration_tests_passing", "end_to_end_tests_passing",
        "accessibility_tests_passing", "regression_tests_passing",
        "production_build", "production_bundle_validation",
        "dependency_audit", "frontend_performance_audit",
    ),
    "runtime_configuration": (
        "runtime_configuration_validation", "api_configuration_validation",
        "authentication_configuration_validation",
        "authorization_behavior_validation", "error_boundaries_validation",
    ),
    "performance": (
        "loading_performance_validation", "route_transitions_validation",
        "api_request_performance_validation", "polling_behavior_validation",
        "telemetry_behavior_validation", "observability_integration_validation",
    ),
    "views": (
        "system_status_validation", "cognitive_dashboard_validation",
        "query_interface_validation", "execution_dashboard_validation",
        "cognitive_trace_validation", "memory_view_validation",
        "knowledge_view_validation", "learning_view_validation",
        "evolution_view_validation", "execution_history_validation",
        "navigation_validation",
    ),
    "browser_behavior": (
        "browser_refresh_validation", "direct_route_access_validation",
        "back_forward_navigation_validation", "mobile_viewport_validation",
        "tablet_viewport_validation", "desktop_viewport_validation",
        "keyboard_navigation_validation", "screen_reader_semantics_validation",
    ),
    "resilience_security": (
        "error_recovery_validation", "retry_behavior_validation",
        "timeout_behavior_validation", "authentication_interruption_validation",
        "authorization_denial_validation", "sensitive_data_protection_validation",
        "no_secret_exposed", "no_credential_exposed",
        "no_known_critical_vulnerability", "no_critical_flow_broken",
    ),
    "findings_and_debt": (
        "critical_findings_fixed", "high_findings_fixed",
        "remaining_findings_classified", "technical_debt_documented",
        "known_limitations_documented",
    ),
    "documentation_release": (
        "readme_updated", "ui_documentation_updated",
        "architecture_documentation_updated", "roadmap_updated",
        "release_notes_updated", "ui_release_checklist_created",
        "demo_checklist_created", "troubleshooting_guide_created",
        "rollback_procedure_created", "ui_release_ready",
    ),
}

ALL_TOPICS = tuple(
    topic for topics in REQUIRED_TOPICS.values() for topic in topics)
