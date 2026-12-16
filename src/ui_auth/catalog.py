"""Catalog of Authentication & Authorization UI requirements (#104).

Topics mirror the issue completion criteria. The backend (V1.30)
remains the authority; the UI reflects declared identity/scopes.
"""
from __future__ import annotations

REQUIRED_TOPICS = {
    "state": (
        "authentication_state", "user_identity_model", "session_model",
        "authentication_flow", "authentication_state_management",
        "session_initialization", "session_restoration",
        "session_expiration_handling", "logout",
    ),
    "views": (
        "login_view", "authentication_form", "authentication_error_state",
        "unauthorized_state", "forbidden_state",
        "authentication_loading", "session_loading", "logout_state",
    ),
    "integration": (
        "api_client_integration", "application_shell_integration",
        "navigation_integration", "protected_routes", "route_guards",
        "permission_aware_ui", "protected_resource_visibility",
        "authentication_context", "authorization_context",
        "correlation_id_preserved", "execution_id_preserved",
    ),
    "errors": (
        "handle_401", "handle_403", "authentication_redirect",
        "forbidden_redirect", "distinct_401_403_behavior",
    ),
    "security": (
        "credentials_protected", "tokens_protected",
        "no_secret_in_frontend", "no_insecure_credential_storage",
        "no_duplicated_authorization_policy",
        "backend_source_of_truth",
    ),
    "tests": (
        "unit_tests", "integration_tests", "authentication_tests",
        "authorization_tests", "protected_route_tests", "tests_401",
        "tests_403", "session_expiration_tests", "logout_tests",
        "regression_tests",
    ),
}
ALL_TOPICS = tuple(
    topic for topics in REQUIRED_TOPICS.values() for topic in topics)

AUTH_MODES = ("session", "api-key", "oidc")
AUTH_STATUSES = (
    "unknown", "initializing", "unauthenticated", "authenticating",
    "authenticated", "expired", "logging-out", "error",
)
ROUTE_SCOPES = {
    "query": "execute", "execution": "read", "history": "read",
    "system-status": "public", "login": "public",
    "unauthorized": "public", "forbidden": "public",
}
FRONTEND_FILES = (
    "frontend/auth.js", "frontend/auth.d.ts", "frontend/app.js",
    "frontend/index.html", "frontend/config.example.json",
)
