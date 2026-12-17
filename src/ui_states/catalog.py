"""Catalog of UI Error & Loading States requirements (#111)."""
from __future__ import annotations
REQUIRED_TOPICS = {
 'model': ('ui_state_model','loading_state','error_state','empty_state','partial_state','unavailable_state','success_state','retry_state','timeout_state','cancelled_state'),
 'components': ('loading_component','skeleton_component','spinner_component','error_component','empty_component','partial_component','unavailable_component','retry_component','timeout_component','global_error_boundary','fallback_ui'),
 'mapping': ('api_error_mapping','http_status_mapping','validation_errors','authentication_errors','authorization_errors','not_found_handling','rate_limit_handling','server_error_handling','network_error_handling','timeout_handling','cancellation_handling'),
 'retry': ('retry_behavior','retry_limits','retry_feedback','no_infinite_retry_loops'),
 'transitions': ('loading_transitions','error_transitions','empty_transitions','partial_rendering','unavailable_rendering','empty_not_error','unavailable_not_empty','auth_401_not_403','timeout_not_server_error'),
 'protection': ('safe_error_messages','error_sanitization','no_stack_traces','no_internal_exceptions','no_secrets','no_credentials','backend_source_of_truth','api_client_owns_communication'),
 'accessibility': ('accessibility_states','keyboard_accessibility','screen_reader_semantics','responsive_behavior','reduced_motion'),
 'integration': ('application_shell_integrated','api_client_integrated','query_integrated','execution_dashboard_integrated','cognitive_trace_integrated','memory_integrated','knowledge_integrated','learning_integrated','evolution_integrated','history_integrated'),
 'tests': ('unit_tests','component_tests','integration_tests','state_transition_tests','error_mapping_tests','retry_tests','security_tests','accessibility_tests','regression_tests'),
}
ALL_TOPICS = tuple(t for ts in REQUIRED_TOPICS.values() for t in ts)
VIEW_STATES = ("idle","loading","success","empty","partial","unavailable","error","retry","timeout","cancelled")
FRONTEND_FILES = ("frontend/states.js","frontend/states.d.ts","frontend/states.css","frontend/app.js","frontend/index.html","frontend/config.example.json")
