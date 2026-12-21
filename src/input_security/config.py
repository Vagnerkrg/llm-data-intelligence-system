"""Configuration for API input security (issue #94).

Stdlib only, provider-neutral, local cost 0.0. Limits are explicit and
configurable; no secret value is ever read here.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

DISCLAIMER = (
    "Input security middleware enforces explicit size, depth and "
    "structure limits before the application layer; schema validation "
    "remains with FastAPI/Pydantic and authorization with #93. A "
    "passing request is not proof every endpoint schema was reviewed."
)


def _int_env(name: str, default: int) -> int:
    try:
        value = int(os.environ.get(name, str(default)))
    except ValueError:
        return default
    return value if value > 0 else default


@dataclass(frozen=True)
class InputSecurityConfig:
    max_body_bytes: int = 10 * 1024 * 1024
    # Upload do app (demonstracao/planos): 30 MB por arquivo no PC e
    # no celular, decisao do dono em 2026-12-21. So a rota de upload
    # usa este teto; JSON e demais rotas seguem nos limites acima.
    max_upload_body_bytes: int = 30 * 1024 * 1024
    max_json_bytes: int = 1024 * 1024
    max_query_params: int = 50
    max_query_value_length: int = 2048
    max_path_length: int = 2048
    max_header_value_length: int = 8192
    max_depth: int = 20
    max_collection_items: int = 1000
    max_string_length: int = 100_000
    max_total_nodes: int = 10_000
    max_numeric_magnitude: float = 1e308

    @classmethod
    def from_env(cls) -> "InputSecurityConfig":
        return cls(
            max_body_bytes=_int_env(
                "LLM_INPUT_SECURITY_MAX_BODY_BYTES", cls.max_body_bytes),
            max_upload_body_bytes=_int_env(
                "LLM_INPUT_SECURITY_MAX_UPLOAD_BODY_BYTES",
                cls.max_upload_body_bytes),
            max_json_bytes=_int_env(
                "LLM_INPUT_SECURITY_MAX_JSON_BYTES", cls.max_json_bytes),
            max_query_params=_int_env(
                "LLM_INPUT_SECURITY_MAX_QUERY_PARAMS", cls.max_query_params),
            max_query_value_length=_int_env(
                "LLM_INPUT_SECURITY_MAX_QUERY_VALUE_LENGTH",
                cls.max_query_value_length),
            max_path_length=_int_env(
                "LLM_INPUT_SECURITY_MAX_PATH_LENGTH", cls.max_path_length),
            max_header_value_length=_int_env(
                "LLM_INPUT_SECURITY_MAX_HEADER_VALUE_LENGTH",
                cls.max_header_value_length),
            max_depth=_int_env(
                "LLM_INPUT_SECURITY_MAX_DEPTH", cls.max_depth),
            max_collection_items=_int_env(
                "LLM_INPUT_SECURITY_MAX_COLLECTION_ITEMS",
                cls.max_collection_items),
            max_string_length=_int_env(
                "LLM_INPUT_SECURITY_MAX_STRING_LENGTH",
                cls.max_string_length),
            max_total_nodes=_int_env(
                "LLM_INPUT_SECURITY_MAX_TOTAL_NODES", cls.max_total_nodes),
        )
