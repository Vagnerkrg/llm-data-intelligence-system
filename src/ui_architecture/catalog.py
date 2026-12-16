"""UI architecture catalog (issue #101): pages, navigation, components,
state models and required blueprint topics. Pure data + validation;
the backend remains the source of truth for every state shown."""
from __future__ import annotations

PAGES = {
    "query": {"route": "/", "purpose": "ask a question over the data"},
    "execution": {"route": "/executions/{id}",
                  "purpose": "progress, answer and cognitive trace"},
    "history": {"route": "/history", "purpose": "past executions"},
    "system_status": {"route": "/status",
                      "purpose": "health and readiness, read-only"},
}

NAVIGATION = ("query", "history", "system_status")

SHELL_REGIONS = ("skip_link", "navigation", "header", "main",
                 "status_area")

COMPONENTS = {
    "shell": ("app_shell", "navigation", "header", "status_area"),
    "primitives": ("button", "input", "textarea", "select", "checkbox",
                   "card", "badge", "alert", "dialog", "table",
                   "timeline", "skeleton", "spinner", "empty_state",
                   "error_state"),
    "execution": ("execution_header", "execution_status",
                  "cognitive_pipeline", "cognitive_trace", "answer",
                  "memory_panel", "knowledge_panel", "learning_panel",
                  "evolution_panel"),
    "trace": ("trace_step", "trace_connector", "stage_duration",
              "confidence_indicator"),
}

BUTTON_VARIANTS = ("primary", "secondary", "ghost", "danger")
INPUT_VARIANTS = ("text", "search", "textarea", "select", "checkbox")
CARD_VARIANTS = ("default", "elevated", "outlined", "status")
SEMANTIC_STATES = ("success", "warning", "error", "neutral", "active",
                   "disabled", "info")

# Async view state: every data-bound region is exactly one of these.
VIEW_STATES = ("idle", "loading", "empty", "success", "partial",
               "stale", "error")

EXECUTION_STATES = ("created", "queued", "running", "succeeded",
                    "failed", "cancelled")
EXECUTION_TRANSITIONS = {
    "created": ("queued", "running", "cancelled"),
    "queued": ("running", "cancelled"),
    "running": ("succeeded", "failed", "cancelled"),
    "succeeded": (), "failed": (), "cancelled": (),
}

COGNITIVE_STAGES = ("understanding", "planning", "retrieval",
                    "reasoning", "tool_execution", "evaluation",
                    "learning", "evolution")
STAGE_STATES = ("pending", "active", "completed", "skipped", "failed")

BREAKPOINTS = {"sm": 480, "md": 768, "lg": 1024, "xl": 1280}

FRONTEND_STRUCTURE = (
    "frontend/design-system/", "frontend/preview/",
    "frontend/src/app/", "frontend/src/pages/",
    "frontend/src/components/", "frontend/src/api-client/",
    "frontend/src/state/", "frontend/src/auth/",
    "frontend/tests/",
)

REQUIRED_TOPICS = {
    "architecture": (
        "ui_architecture", "application_boundaries",
        "component_architecture", "page_architecture",
        "navigation_architecture", "state_management",
        "api_communication", "authentication_strategy",
        "authorization_strategy", "error_handling", "loading_states",
        "empty_states", "execution_state_model",
        "cognitive_state_model", "responsive_strategy",
        "accessibility_baseline", "architecture_diagram",
        "component_map", "navigation_map", "ux_flow",
        "frontend_folder_structure", "frontend_testing_strategy",
        "frontend_documentation_strategy",
    ),
    "design_system": (
        "design_system", "typography", "spacing_system", "layout_grid",
        "component_hierarchy", "button_variants", "input_variants",
        "card_variants", "status_indicators", "badges", "alerts",
        "dialogs", "tables", "timeline_components",
        "trace_primitives", "loading_indicators", "error_components",
        "navigation_components", "execution_status_visualization",
        "cognitive_pipeline_visualization", "color_semantics",
        "ux_principles", "responsive_breakpoints",
    ),
}
ALL_TOPICS = tuple(t for topics in REQUIRED_TOPICS.values()
                   for t in topics)


def valid_execution_transition(current: str, nxt: str) -> bool:
    return nxt in EXECUTION_TRANSITIONS.get(current, ())


def stage_progress(states: dict) -> dict:
    """Progress from declared stage states only; unknown stage or
    state is rejected, never guessed."""
    unknown = sorted(set(states) - set(COGNITIVE_STAGES))
    if unknown:
        raise ValueError(f"unknown cognitive stages: {unknown}")
    for stage, state in states.items():
        if state not in STAGE_STATES:
            raise ValueError(f"invalid state for {stage}: {state}")
    completed = sum(1 for s in states.values() if s == "completed")
    return {"declared": len(states), "completed": completed,
            "stages": {stage: states.get(stage, "pending")
                       for stage in COGNITIVE_STAGES}}
