"""Catalog of Application Shell requirements (issue #102).

Topics mirror the issue's completion criteria. Routes/pages match the
#101 blueprint; adding a page later must not change the shell structure.
"""
from __future__ import annotations

REQUIRED_TOPICS = {
    "structure": (
        "frontend_structure", "application_shell", "app_layout",
        "header", "navigation", "sidebar_or_nav_panel",
        "main_content_area", "status_area", "page_container",
        "responsive_layout",
    ),
    "state": (
        "navigation_state", "active_route_state", "global_loading_state",
        "global_error_state", "notification_mechanism",
        "application_initialization",
    ),
    "configuration": (
        "frontend_configuration", "environment_configuration",
        "public_frontend_config_only",
    ),
    "design_system": (
        "design_system_integration", "typography", "spacing", "grid",
        "buttons", "cards", "status_indicators", "alerts",
        "loading_components", "error_components",
    ),
    "routes": (
        "main_routes", "query_placeholder", "execution_placeholder",
        "history_placeholder", "system_status_placeholder",
        "fallback_route", "not_found_page", "error_boundary",
    ),
    "accessibility": (
        "accessibility_baseline", "keyboard_navigation", "semantic_html",
        "responsive_breakpoints",
    ),
    "tests": (
        "component_tests", "navigation_tests", "layout_tests",
        "accessibility_tests", "regression_tests",
    ),
}
ALL_TOPICS = tuple(
    topic for topics in REQUIRED_TOPICS.values() for topic in topics)

ROUTES = ("query", "execution", "history", "system-status")
DEFAULT_ROUTE = "query"
BREAKPOINTS_PX = (480, 768, 1024, 1280)
ENVIRONMENTS = ("development", "testing", "staging", "production")
FRONTEND_FILES = (
    "frontend/index.html", "frontend/app.css", "frontend/app.js",
    "frontend/config.example.json",
)
