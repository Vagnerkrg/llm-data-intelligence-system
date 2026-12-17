"""Required documentation topics for issue #113 (Document UI
Architecture & User Experience). Each topic must be declared with a
document reference; the gate never assumes a topic is documented."""
from __future__ import annotations

REQUIRED_TOPICS = {
    "architecture": (
        "ui_architecture", "application_shell", "component_architecture",
        "page_architecture", "navigation_architecture", "state_management",
        "component_hierarchy",
    ),
    "integration": (
        "api_client_integration", "authentication_integration",
        "authorization_integration", "api_ui_contract",
        "frontend_configuration",
    ),
    "states": (
        "error_handling", "loading_states", "empty_states",
        "partial_states", "unavailable_states", "execution_state_model",
        "cognitive_state_model", "status_indicators",
    ),
    "design": (
        "design_system", "typography", "spacing_system", "layout_system",
        "responsive_strategy", "accessibility_strategy",
    ),
    "views": (
        "cognitive_pipeline", "cognitive_trace", "memory_view",
        "knowledge_view", "learning_view", "evolution_view",
        "execution_history", "query_interface",
    ),
    "security": (
        "ui_security_requirements", "data_protection",
        "authentication_ux", "authorization_ux",
    ),
    "flows": (
        "ux_principles", "primary_user_flows", "execution_flow",
        "error_recovery_flow", "navigation_flow",
    ),
    "testing": (
        "frontend_testing_strategy", "integration_testing",
    ),
    "artifacts": (
        "readme_updated", "architecture_documentation_updated",
        "ui_documentation_updated", "roadmap_updated",
        "maturity_dashboard_updated", "engineering_checkpoint_updated",
        "ui_runbook",
    ),
}

ALL_TOPICS = tuple(
    topic for topics in REQUIRED_TOPICS.values() for topic in topics)

# Module documentation this consolidation indexes (issues #101-#112).
MODULE_DOCS = {
    "ui_architecture": "docs/ui/architecture.md",
    "design_system": "docs/ui/design-system.md",
    "application_shell": "docs/ui/application-shell.md",
    "api_client": "docs/ui/api-client.md",
    "authentication_authorization": "docs/ui/authentication-authorization.md",
    "query_interface": "docs/ui/query-interface.md",
    "execution_dashboard": "docs/ui/execution-dashboard.md",
    "cognitive_trace": "docs/ui/cognitive-trace.md",
    "memory_knowledge": "docs/ui/memory-knowledge.md",
    "learning_evolution": "docs/ui/learning-evolution.md",
    "execution_history": "docs/ui/execution-history.md",
    "error_loading_states": "docs/ui/error-loading-states.md",
    "integration_testing": "docs/ui/integration-testing.md",
    "consolidated": "docs/ui/overview.md",
    "runbook": "docs/ui/runbook.md",
}
