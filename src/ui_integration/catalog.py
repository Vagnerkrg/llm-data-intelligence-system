"""Catalog of UI Integration Test Suite requirements (#112)."""
from __future__ import annotations
REQUIRED_TOPICS = {
 'strategy': ('test_strategy_defined','api_fixtures_created','api_mocks_created','authentication_mocks_created','authorization_mocks_created','execution_mocks_created','cognitive_trace_mocks_created','memory_mocks_created','knowledge_mocks_created','learning_mocks_created','evolution_mocks_created','history_mocks_created','complete_execution_scenarios'),
 'shell_views': ('application_shell_tests','navigation_tests','api_client_integration_tests','authentication_flow_tests','authorization_flow_tests','protected_route_tests','query_interface_tests','execution_dashboard_tests','cognitive_trace_tests','memory_tests','knowledge_tests','learning_tests','evolution_tests','history_tests'),
 'states_errors': ('loading_state_tests','error_state_tests','empty_state_tests','partial_state_tests','unavailable_state_tests','retry_tests','timeout_tests','http_401_tests','http_403_tests','http_404_tests','http_422_tests','http_429_tests','http_5xx_tests','network_failure_tests'),
 'lifecycle_propagation': ('execution_lifecycle_tests','execution_state_transition_tests','cross_view_navigation_tests','execution_id_propagation_tests','correlation_id_propagation_tests','api_contract_tests'),
 'protection': ('data_sanitization_tests','sensitive_data_protection_tests','no_sensitive_data_exposed','no_direct_backend_access','accessibility_tests','responsive_tests','regression_tests'),
 'completion': ('full_suite_executed','no_critical_flow_broken','strategy_documented'),
}
ALL_TOPICS = tuple(t for ts in REQUIRED_TOPICS.values() for t in ts)
FRONTEND_LAYERS = ("frontend/api-client.js","frontend/auth.js","frontend/query.js","frontend/execution.js","frontend/trace.js","frontend/memory-knowledge.js","frontend/learning-evolution.js","frontend/history.js","frontend/states.js","frontend/app.js","frontend/index.html")
TEST_FILES = ("tests/test_ui_integration/test_ui_integration.py","tests/test_ui_integration/fixtures.js")
