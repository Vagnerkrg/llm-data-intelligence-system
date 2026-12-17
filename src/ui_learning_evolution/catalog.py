"""Catalog of Learning & Evolution Views requirements (#109)."""
from __future__ import annotations
REQUIRED_TOPICS = {
 'views': ('learning_view','evolution_view','learning_summary','evolution_summary','learning_signal','learning_outcome','evolution_decision','adaptation_result','learning_state','evolution_state'),
 'states': ('learning_loading_state','evolution_loading_state','learning_empty_state','evolution_empty_state','learning_unavailable_state','evolution_unavailable_state','learning_error_state','evolution_error_state','unknown_state_fallback'),
 'learning': ('learning_signals_displayed','learning_outcomes_displayed','evaluation_to_learning_when_available','knowledge_updates_when_available','learning_details'),
 'evolution': ('evolution_decisions_displayed','risk_level_when_available','adaptation_status','adaptation_result_displayed','before_after_when_available','evolution_history_when_supported','evolution_details'),
 'events': ('timestamps_displayed','execution_context_when_available','event_expansion','event_collapse','learning_event_selection','evolution_event_selection'),
 'integration': ('api_client_integrated','execution_dashboard_integrated','cognitive_trace_integrated','memory_knowledge_integrated','authentication_integrated','authorization_integrated'),
 'protection': ('data_sanitization','sensitive_data_protection','content_limits','responsive_layout','accessibility','no_learning_or_evolution_logic_in_ui','no_adaptation_execution','no_invented_signal_decision_risk_or_result'),
 'tests': ('unit_tests','component_tests','integration_tests','state_tests','learning_signal_tests','evolution_decision_tests','error_tests','security_tests','accessibility_tests','regression_tests'),
}
ALL_TOPICS = tuple(t for ts in REQUIRED_TOPICS.values() for t in ts)
VIEW_STATES = ("idle","loading","ready","empty","unavailable","not_found","error","unknown")
KINDS = ("learning","evolution")
FRONTEND_FILES = ("frontend/learning-evolution.js","frontend/learning-evolution.d.ts","frontend/learning-evolution.css","frontend/app.js","frontend/index.html","frontend/config.example.json")
