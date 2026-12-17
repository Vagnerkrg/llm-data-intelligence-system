"""Catalog of Query Interface requirements (#105).

Topics mirror the issue completion criteria. The API remains the
source of truth; the UI only collects and submits the question
through the API Client (#103) under Authentication & Authorization
(#104).
"""
from __future__ import annotations

REQUIRED_TOPICS = {
    "page": (
        "query_page", "query_input", "query_form", "submit",
        "submit_button", "keyboard_submit", "disabled_state",
    ),
    "validation": (
        "input_validation", "query_size_limit",
        "frontend_validation_not_backend",
    ),
    "states": (
        "initial_state", "empty_state", "loading_state",
        "processing_state", "success_state", "error_state",
        "timeout_state", "cancellation", "execution_feedback",
    ),
    "integration": (
        "api_client_integrated", "authentication_integrated",
        "authorization_integrated", "post_ask_integrated",
        "execution_id_captured", "execution_id_in_ui_state",
        "execution_view_prepared",
    ),
    "errors": (
        "handle_400", "handle_401", "handle_403", "handle_422",
        "handle_500", "handle_503", "handle_timeout",
        "sanitized_messages", "internal_details_protected",
    ),
    "extras": (
        "recent_history", "query_examples", "accessibility",
        "responsive_layout",
    ),
    "tests": (
        "unit_tests", "component_tests", "integration_tests",
        "validation_tests", "error_state_tests", "loading_state_tests",
        "accessibility_tests", "regression_tests",
    ),
}
ALL_TOPICS = tuple(
    topic for topics in REQUIRED_TOPICS.values() for topic in topics)

QUERY_STATUSES = (
    "initial", "empty", "ready", "loading", "processing",
    "success", "error", "timeout", "cancelled",
)
ERROR_KEYS = (
    "validation", "authentication", "authorization", "timeout",
    "unavailable", "server", "network", "cancelled", "contract",
    "unexpected",
)
FRONTEND_FILES = (
    "frontend/query.js", "frontend/query.d.ts", "frontend/query.css",
    "frontend/app.js", "frontend/index.html",
    "frontend/config.example.json",
)
