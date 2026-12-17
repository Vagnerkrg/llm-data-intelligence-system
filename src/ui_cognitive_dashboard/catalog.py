"""Required topics for issue #116 (Cognitive Dashboard). Each topic
must be declared with an evidence reference; the gate never assumes
a topic is implemented or validated and never invents dashboard
data, states or metrics."""
from __future__ import annotations

REQUIRED_TOPICS = {
    "page": (
        "cognitive_dashboard_page", "cognitive_dashboard_layout",
        "execution_summary", "cognitive_pipeline_overview",
        "cognitive_state_summary", "final_answer_section",
    ),
    "stage_status": (
        "reasoning_status", "planning_status", "execution_status",
        "evaluation_status", "learning_status", "evolution_status",
        "adaptation_status", "active_stage", "completed_stages",
        "failed_stages", "pending_stages",
    ),
    "summaries": (
        "cognitive_trace_summary", "memory_summary",
        "knowledge_summary", "learning_summary", "evolution_summary",
        "performance_summary", "system_status_summary",
    ),
    "visualization": (
        "execution_lifecycle_visualization",
        "cognitive_pipeline_visualization", "status_indicators",
        "execution_progress", "timestamps", "duration",
        "cognitive_state_transitions",
    ),
    "navigation": (
        "trace_navigation", "memory_navigation",
        "knowledge_navigation", "learning_navigation",
        "evolution_navigation", "history_navigation",
        "system_status_navigation",
    ),
    "integration": (
        "query_interface_integration", "execution_dashboard_integration",
        "cognitive_trace_integration", "memory_integration",
        "knowledge_integration", "learning_integration",
        "evolution_integration", "execution_history_integration",
        "system_status_integration", "api_client_integration",
        "authentication_integration", "authorization_integration",
    ),
    "states": (
        "loading_state", "partial_state", "completed_state",
        "failed_state", "unavailable_state", "error_state",
        "refresh", "automatic_updates",
    ),
    "ux_security": (
        "responsive_layout", "accessibility", "visual_hierarchy",
        "progressive_disclosure", "safe_data_rendering",
        "sensitive_data_protection",
    ),
    "testing": (
        "unit_tests", "component_tests", "ui_api_integration_tests",
        "cognitive_lifecycle_tests", "navigation_tests",
        "state_transition_tests", "error_state_tests",
        "accessibility_tests", "responsive_layout_tests",
        "regression_tests",
    ),
}

ALL_TOPICS = tuple(
    topic for topics in REQUIRED_TOPICS.values() for topic in topics)
