"""Catalog of Execution Dashboard requirements (#106).

Topics mirror the issue completion criteria. The backend remains
the source of truth; the dashboard only renders execution and
cognitive-state data returned through the API Client (#103).
"""
from __future__ import annotations

REQUIRED_TOPICS = {
    "page": (
        "execution_page", "execution_header", "execution_status",
        "execution_summary", "answer_section", "execution_metadata",
        "execution_id_display", "status_visualization",
        "lifecycle_visualization", "timestamps_display",
        "duration_when_available", "progress_when_supported",
    ),
    "updates": (
        "polling_when_necessary", "execution_state_updated",
        "manual_refresh", "cancellation_when_supported",
        "polling_limits", "polling_stops_on_terminal",
    ),
    "states": (
        "loading_state", "partial_state", "completed_state",
        "failed_state", "timeout_state", "unavailable_state",
        "not_found_state", "error_state", "unknown_state_fallback",
    ),
    "integration": (
        "api_client_integrated", "execution_api_integrated",
        "cognitive_state_api_integrated", "authentication_integrated",
        "authorization_integrated",
    ),
    "navigation": (
        "trace_navigation", "memory_navigation",
        "knowledge_navigation", "learning_navigation",
        "evolution_navigation",
    ),
    "presentation": (
        "final_result_display", "metadata_display",
        "status_indicators", "formatted_timestamps",
        "responsive_layout", "accessibility",
        "sanitized_errors", "no_inferred_states",
    ),
    "tests": (
        "unit_tests", "component_tests", "integration_tests",
        "execution_state_tests", "polling_tests",
        "error_state_tests", "accessibility_tests",
        "regression_tests",
    ),
}
ALL_TOPICS = tuple(
    topic for topics in REQUIRED_TOPICS.values() for topic in topics)

EXECUTION_STATUSES = (
    "created", "pending", "queued", "running", "completed",
    "failed", "timeout", "cancelled",
)
VIEW_STATES = (
    "idle", "loading", "running", "partial", "completed",
    "failed", "timeout", "unavailable", "not_found", "error",
    "unknown",
)
COGNITIVE_STAGES = (
    "reasoning", "planning", "execution", "memory", "knowledge",
    "evaluation", "learning", "evolution", "adaptation",
)
FRONTEND_FILES = (
    "frontend/execution.js", "frontend/execution.d.ts",
    "frontend/execution.css", "frontend/app.js",
    "frontend/index.html", "frontend/config.example.json",
)
