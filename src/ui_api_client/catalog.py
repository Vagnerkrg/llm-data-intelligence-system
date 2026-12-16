"""Catalog of API Client Layer requirements (issue #103).

Topics mirror the issue completion criteria. Endpoint and model names
mirror the public V1.29 contract; the executions list is explicitly
unsupported until that contract gains a list endpoint.
"""
from __future__ import annotations

REQUIRED_TOPICS = {
    "client": (
        "api_client", "api_client_interface", "http_transport_abstraction",
        "api_configuration", "base_url_externalized", "request_builder",
        "response_parser", "timeout", "retry_policy", "cancellation",
    ),
    "security": (
        "authentication_integration", "authorization_integration",
        "correlation_id", "execution_id", "request_headers",
        "response_headers", "public_frontend_only",
    ),
    "errors": (
        "error_mapping", "validation_errors", "authentication_errors",
        "authorization_errors", "not_found_errors", "conflict_errors",
        "timeout_errors", "infrastructure_errors", "unexpected_errors",
    ),
    "models": (
        "execution_model", "execution_trace_model", "cognitive_state_model",
        "memory_model", "knowledge_model", "learning_model",
        "evolution_model", "api_error_model",
    ),
    "methods": (
        "ask", "get_executions", "get_execution", "get_execution_trace",
        "get_cognitive_state", "get_memory", "get_knowledge",
        "get_learning", "get_evolution", "get_system_status",
    ),
    "integration": (
        "no_direct_http_in_components", "application_shell_integration",
        "state_management_integration", "error_handling_integration",
        "authentication_state_integration",
        "authorization_state_integration", "loading_state_integration",
        "request_lifecycle", "response_normalization",
    ),
    "tests": (
        "unit_tests", "integration_tests", "contract_tests",
        "error_handling_tests", "timeout_tests", "cancellation_tests",
        "regression_tests",
    ),
}
ALL_TOPICS = tuple(
    topic for topics in REQUIRED_TOPICS.values() for topic in topics)

METHODS = (
    "ask", "getExecutions", "getExecution", "getExecutionTrace",
    "getCognitiveState", "getMemory", "getKnowledge", "getLearning",
    "getEvolution", "getSystemStatus",
)
MODELS = (
    "ExecutionModel", "ExecutionTraceModel", "CognitiveStateModel",
    "MemoryModel", "KnowledgeModel", "LearningModel", "EvolutionModel",
    "ApiErrorModel", "SystemStatusModel",
)
ERROR_KINDS = (
    "validation", "authentication", "authorization", "not_found",
    "conflict", "rate_limit", "timeout", "infrastructure", "network",
    "cancelled", "contract", "unexpected",
)
ENDPOINTS = {
    "ask": "POST /api/v1/ask",
    "executions": "GET /api/v1/executions (unsupported by V1.29 contract)",
    "execution": "GET /api/v1/executions/{execution_id}",
    "trace": "GET /api/v1/executions/{execution_id}/trace",
    "cognitive_state": "GET /api/v1/executions/{execution_id}/cognitive-state",
    "memory": "GET /api/v1/executions/{execution_id}/memory",
    "knowledge": "GET /api/v1/executions/{execution_id}/knowledge",
    "learning": "GET /api/v1/executions/{execution_id}/learning",
    "evolution": "GET /api/v1/executions/{execution_id}/evolution",
    "system_status": "GET /health",
}
FRONTEND_FILES = (
    "frontend/api-client.js", "frontend/api-client.d.ts",
    "frontend/app.js", "frontend/index.html",
    "frontend/config.example.json",
)
