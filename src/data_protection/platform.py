"""Declared data-protection baseline with fail-closed gate (#96).

Distinct from #95 (config secrets) and V1.28 observability: this layer
owns classification, redaction/masking, secure formatters, retention
and prompt/response minimization. Declarations carry metadata only.
Empty = "insufficient data"; ready never proves no leak exists.
"""
from __future__ import annotations

from datetime import datetime, timezone

from .config import DataProtectionConfig
from .core import (CLASSIFICATIONS, classify_field, format_event,
                   format_metrics, format_trace, redact_payload,
                   redact_text, sanitize_error, sanitize_response)
from .store import JsonlStore, assert_no_secrets

CAPABILITIES = (
    "data_protection_policy", "sensitive_data_classification",
    "agent_runtime_reviewed", "cognitive_pipeline_reviewed",
    "memory_reviewed", "knowledge_reviewed", "learning_reviewed",
    "evolution_reviewed", "execution_trace_reviewed",
    "structured_events_reviewed", "metrics_reviewed",
    "error_tracking_reviewed", "api_responses_reviewed",
    "redaction", "masking", "secure_logging_formatter",
    "secure_trace_formatter", "secure_error_formatter",
    "secrets_protected", "credentials_protected", "tokens_protected",
    "api_keys_protected", "auth_data_protected", "trace_content_control",
    "data_minimization", "retention_policy", "data_disposal",
    "least_privilege_access", "prompt_logging_controlled",
    "response_logging_controlled", "exception_sanitization",
    "api_response_sanitization", "observability_storage_reviewed",
    "fixtures_reviewed", "no_production_data_in_tests",
)
SURFACES = ("agent_runtime", "cognitive_pipeline", "memory", "knowledge",
            "learning", "evolution", "execution_trace", "structured_events",
            "metrics", "error_tracking", "api_responses",
            "observability_storage", "fixtures")
DISCLAIMER = ("ready means the declared baseline was reviewed; it does "
              "not prove no sensitive data leaks anywhere at runtime.")


def _parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


class DataProtectionPlatform:
    def __init__(self, config: DataProtectionConfig | None = None,
                 store: JsonlStore | None = None):
        self.config = config or DataProtectionConfig()
        self.store = store or JsonlStore(self.config.store_path)
        self._declaration: dict | None = None
        for record in self.store.load():
            if record.get("kind") == "declaration":
                self._declaration = record

    def declare(self, payload: dict) -> dict:
        assert_no_secrets(payload)
        items = payload.get("items") or []
        for item in items:
            if item.get("classification") not in CLASSIFICATIONS:
                raise ValueError("item classification invalid")
            if not item.get("name") or item.get("surface") not in SURFACES:
                raise ValueError("item requires name and known surface")
        record = {
            "kind": "declaration",
            "declared_by": payload.get("declared_by"),
            "approved_by": payload.get("approved_by"),
            "declared_at": payload.get("declared_at"),
            "items": items,
            "capabilities": list(payload.get("capabilities") or []),
            "retention_days": payload.get("retention_days"),
            "prompt_logging": bool(payload.get("prompt_logging")),
            "response_logging": bool(payload.get("response_logging")),
        }
        self.store.append(record)
        self._declaration = record
        return record

    def protect(self, payload: dict) -> dict:
        return {"redacted": redact_payload(payload or {}),
                "response": sanitize_response(payload or {})}

    def gate(self, now: datetime | None = None) -> dict:
        now = now or datetime.now(timezone.utc)
        declaration = self._declaration
        if not declaration or not declaration.get("items"):
            return {"status": "insufficient data", "ready": False,
                    "blockers": ["no declaration"], "disclaimer": DISCLAIMER}
        blockers = []
        levels = {i["classification"] for i in declaration["items"]}
        for level in CLASSIFICATIONS:
            if level not in levels:
                blockers.append(f"no {level} data classified")
        surfaces = {i["surface"] for i in declaration["items"]}
        for surface in SURFACES:
            if surface not in surfaces:
                blockers.append(f"surface not reviewed: {surface}")
        missing = [c for c in CAPABILITIES
                   if c not in declaration.get("capabilities", [])]
        blockers += [f"capability not declared: {c}" for c in missing]
        if not declaration.get("retention_days"):
            blockers.append("retention policy required")
        if declaration.get("prompt_logging") or \
                declaration.get("response_logging"):
            blockers.append(
                "indiscriminate prompt/response logging not allowed")
        declared_by = declaration.get("declared_by")
        approved_by = declaration.get("approved_by")
        if not declared_by or not approved_by or declared_by == approved_by:
            blockers.append("independent approval required")
        declared_at = declaration.get("declared_at")
        if not declared_at:
            blockers.append("declared_at required")
        elif (now - _parse_time(declared_at)).days > \
                self.config.declaration_max_age_days:
            blockers.append("declaration stale")
        return {"status": "ready" if not blockers else "blocked",
                "ready": not blockers, "blockers": blockers,
                "disclaimer": DISCLAIMER}

    def summary(self) -> dict:
        declaration = self._declaration or {}
        items = declaration.get("items") or []
        counts = {level: sum(1 for i in items
                             if i.get("classification") == level)
                  for level in CLASSIFICATIONS}
        return {"items_declared": len(items), "by_classification": counts,
                "prompt_logging": self.config.prompt_logging,
                "response_logging": self.config.response_logging,
                "retention_days": self.config.retention_days,
                "gate": self.gate()}

    # Formatter surface (secure by default)
    classify = staticmethod(classify_field)
    redact_text = staticmethod(redact_text)
    format_trace = staticmethod(format_trace)
    format_event = staticmethod(format_event)
    format_metrics = staticmethod(format_metrics)
    sanitize_error = staticmethod(sanitize_error)
