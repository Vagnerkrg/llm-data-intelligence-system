"""Required topics for issue #115 (UI Performance & Telemetry). Each
topic must be declared with an evidence reference; the gate never
assumes a topic is implemented or validated, and never collects or
invents telemetry data."""
from __future__ import annotations

REQUIRED_TOPICS = {
    "model": (
        "ui_performance_model", "ui_telemetry_model",
        "telemetry_event_model",
    ),
    "measurement": (
        "application_startup_measurement", "page_load_measurement",
        "route_transition_measurement",
        "api_request_duration_measurement",
        "api_response_measurement", "query_submission_latency",
        "execution_dashboard_loading_measurement",
        "trace_loading_measurement", "memory_view_loading_measurement",
        "knowledge_view_loading_measurement",
        "learning_view_loading_measurement",
        "evolution_view_loading_measurement",
        "history_loading_measurement", "error_rate_measurement",
        "retry_rate_measurement", "timeout_rate_measurement",
        "cancelled_request_measurement",
        "frontend_resource_measurement", "core_web_vitals",
    ),
    "correlation": (
        "correlation_id_propagation", "execution_id_correlation",
    ),
    "pipeline": (
        "telemetry_event_batching", "telemetry_sampling",
        "telemetry_configuration", "telemetry_enable_disable",
        "development_mode_telemetry", "production_telemetry",
    ),
    "privacy": (
        "privacy_filtering", "sensitive_data_filtering",
        "query_content_protection", "secrets_protected",
        "credentials_protected", "tokens_protected",
        "raw_prompts_protected", "raw_responses_protected",
    ),
    "isolation": (
        "telemetry_failure_isolation",
        "telemetry_not_required_for_application",
    ),
    "integration": (
        "api_client_integration", "application_shell_integration",
        "ui_error_handling_integration", "system_status_integration",
    ),
    "thresholds": (
        "performance_thresholds", "slow_request_detection",
        "slow_page_detection", "telemetry_diagnostics",
    ),
    "testing": (
        "unit_tests", "integration_tests", "performance_tests",
        "telemetry_tests", "privacy_tests", "failure_isolation_tests",
        "regression_tests",
    ),
}

ALL_TOPICS = tuple(
    topic for topics in REQUIRED_TOPICS.values() for topic in topics)
