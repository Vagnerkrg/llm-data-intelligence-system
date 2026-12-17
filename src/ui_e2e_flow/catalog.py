"""Required topics for issue #117 (End-to-End Cognitive User Flow).
Each topic must be declared with an evidence reference; the gate
never assumes a flow works and never invents execution data."""
from __future__ import annotations

REQUIRED_TOPICS = {
    "flow_integration": (
        "query_cognitive_dashboard_integration", "query_execution_dashboard_integration",
        "execution_id_integration", "cognitive_execution_integration",
        "cognitive_trace_integration", "cognitive_memory_integration",
        "cognitive_knowledge_integration", "cognitive_learning_integration",
        "cognitive_evolution_integration", "cognitive_history_integration",
        "cognitive_system_status_integration", "navigation_flow",
    ),
    "context_preservation": (
        "route_state_preservation", "execution_context_preservation",
        "query_context_preservation", "browser_refresh_handling",
        "direct_route_access", "back_forward_navigation",
        "execution_recovery", "execution_reload",
    ),
    "lifecycle_flows": (
        "completed_execution_flow", "running_execution_flow",
        "failed_execution_flow", "timeout_execution_flow",
        "unavailable_execution_flow", "polling_lifecycle",
        "polling_termination",
    ),
    "interruption_recovery": (
        "authentication_interruption", "authorization_interruption",
        "api_failure_recovery", "retry_flow",
    ),
    "propagation": (
        "final_answer_propagation", "cognitive_state_propagation",
        "trace_context_propagation", "memory_context_propagation",
        "knowledge_context_propagation", "learning_context_propagation",
        "evolution_context_propagation",
    ),
    "consistent_states": (
        "consistent_loading_states", "consistent_error_states",
        "consistent_empty_states", "consistent_unavailable_states",
        "global_notification_behavior", "transition_user_feedback",
    ),
    "validation": (
        "navigation_consistency_validation", "execution_context_consistency_validation",
        "api_client_usage_validation", "authentication_flow_validation",
        "authorization_flow_validation", "observability_integration_validation",
        "telemetry_integration_validation", "accessibility_validation",
        "responsive_behavior_validation",
    ),
    "testing": (
        "end_to_end_tests", "happy_path_tests",
        "failure_path_tests", "recovery_tests",
        "authentication_tests", "authorization_tests",
        "navigation_tests", "execution_lifecycle_tests",
        "regression_tests",
    ),
    "boundaries": (
        "no_duplicated_cognitive_logic", "no_direct_backend_access",
        "no_secret_exposure", "no_sensitive_data_exposure",
    ),
}

ALL_TOPICS = tuple(
    topic for topics in REQUIRED_TOPICS.values() for topic in topics)
