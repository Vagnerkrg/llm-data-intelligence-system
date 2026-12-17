"""Catalog of Execution History requirements (#110)."""
from __future__ import annotations
REQUIRED_TOPICS = {
 'page': ('history_page','execution_history_list','execution_history_item','execution_summary_card','execution_status','execution_timestamp','execution_duration_when_available','execution_identifier','query_summary_when_available','result_summary_when_available'),
 'pagination': ('pagination','page_size','next_previous_navigation','sorting','filtering','status_filter','date_filter_when_supported','execution_id_search','query_search_when_supported'),
 'states': ('empty_state','loading_state','error_state','unavailable_state','unknown_state_fallback','refresh'),
 'navigation': ('execution_navigation','trace_navigation','memory_navigation','knowledge_navigation','learning_navigation','evolution_navigation'),
 'integration': ('api_client_integrated','authentication_integrated','authorization_integrated','error_401','error_403','error_404','error_429_when_applicable','error_500','timeout_handled'),
 'protection': ('query_summary_sanitized','sensitive_data_protection','content_limits','responsive_layout','accessibility','backend_source_of_truth','no_independent_execution_storage','no_invented_history_when_list_unsupported'),
 'tests': ('unit_tests','component_tests','integration_tests','pagination_tests','sorting_tests','filtering_tests','navigation_tests','error_state_tests','security_tests','accessibility_tests','regression_tests'),
}
ALL_TOPICS = tuple(t for ts in REQUIRED_TOPICS.values() for t in ts)
VIEW_STATES = ("idle","loading","ready","empty","unavailable","not_found","error","unknown")
FRONTEND_FILES = ("frontend/history.js","frontend/history.d.ts","frontend/history.css","frontend/app.js","frontend/index.html","frontend/config.example.json")
