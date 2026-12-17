"""Catalog of Cognitive Trace Visualization requirements (#107).

Topics mirror the issue completion criteria. The backend remains
the source of truth; the view only renders trace events returned
through the API Client (#103) in backend order.
"""
from __future__ import annotations

REQUIRED_TOPICS = {
    "view": (
        "cognitive_trace_view", "trace_timeline", "trace_event",
        "trace_stage", "trace_details_panel", "temporal_timeline",
        "event_ordering", "stage_grouping", "event_expansion",
        "event_collapse", "event_selection", "active_event",
        "completed_event", "running_event", "error_event",
        "skipped_event", "stage_status", "timestamps_display",
        "duration_when_available", "execution_id_display",
        "correlation_id_when_available",
    ),
    "stages": (
        "reasoning_stage", "planning_stage", "execution_stage",
        "evaluation_stage", "learning_stage", "evolution_stage",
        "tool_calls_when_available", "memory_events_when_available",
        "knowledge_events_when_available",
        "governance_events_when_applicable",
        "security_events_when_applicable",
    ),
    "integration": (
        "api_client_integrated", "execution_dashboard_integrated",
        "execution_trace_api_integrated",
        "observability_contract_integrated",
    ),
    "states": (
        "loading_state", "empty_state", "partial_state",
        "unavailable_state", "error_state", "refresh_when_applicable",
        "incremental_update_when_supported",
    ),
    "presentation": (
        "sensitive_data_protection", "metadata_sanitization",
        "responsive_layout", "accessibility",
        "backend_order_preserved", "no_inferred_causality",
    ),
    "tests": (
        "unit_tests", "component_tests", "integration_tests",
        "ordering_tests", "stage_state_tests", "error_state_tests",
        "sensitive_data_tests", "accessibility_tests",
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
    "idle", "loading", "ready", "empty", "partial", "unavailable",
    "not_found", "error", "unknown",
)
TRACE_STAGES = (
    "reasoning", "planning", "execution", "evaluation",
    "learning", "evolution",
)
EVENT_CATEGORIES = (
    "tool", "memory", "knowledge", "governance", "security", "other",
)
FRONTEND_FILES = (
    "frontend/trace.js", "frontend/trace.d.ts",
    "frontend/trace.css", "frontend/app.js",
    "frontend/index.html", "frontend/config.example.json",
)
