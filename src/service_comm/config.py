"""Service communication configuration (LLM_SVC_*), stdlib only."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field


def _parse_json_list(raw: str) -> list:
    try:
        value = json.loads(raw) if raw.strip() else []
    except (ValueError, TypeError):
        return []
    return value if isinstance(value, list) else []


@dataclass
class ServiceCommConfig:
    environment: str = "development"
    data_dir: str = "data/service_comm"
    # Declared registry (logical names only, never addresses):
    # [{"name": "api", "version": "1.2.0", "visibility": "public",
    #   "kind": "api", "protocol": "https",
    #   "endpoints": [{"name": "ask", "method": "POST",
    #                  "path": "/api/v1/ask", "version": "1.0.0"}],
    #   "healthy": true}, ...]
    services: list = field(default_factory=list)
    # Declared call policies:
    # [{"consumer": "api", "provider": "agent-runtime",
    #   "timeout_ms": 5000, "max_retries": 2, "idempotent": true,
    #   "circuit_breaker": {"failure_threshold": 5,
    #                       "reset_timeout_s": 30}}]
    policies: list = field(default_factory=list)
    cost_monthly: float = 0.0  # local model, no paid service

    @classmethod
    def from_env(cls) -> "ServiceCommConfig":
        return cls(
            environment=os.environ.get("LLM_SVC_ENVIRONMENT", "development"),
            data_dir=os.environ.get("LLM_SVC_DATA_DIR", "data/service_comm"),
            services=_parse_json_list(os.environ.get("LLM_SVC_SERVICES", "")),
            policies=_parse_json_list(os.environ.get("LLM_SVC_POLICIES", "")),
        )
