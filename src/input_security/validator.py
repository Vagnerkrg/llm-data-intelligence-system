"""Structural input validation (issue #94).

Fail closed, allow known-good shapes only, never mutate valid input
and never echo rejected content back to the caller: errors carry a
stable code only, so sensitive request data cannot leak through them.
"""
from __future__ import annotations

import math
import unicodedata

from src.input_security.config import InputSecurityConfig

# Bidirectional / invisible format controls that enable spoofing.
_FORBIDDEN_FORMAT = {"\u200e", "\u200f", "\u202a", "\u202b", "\u202c",
                     "\u202d", "\u202e", "\u2066", "\u2067", "\u2068",
                     "\u2069", "\ufeff"}
_ALLOWED_CONTROLS = {"\n", "\r", "\t"}


class InputSecurityError(ValueError):
    """Rejection with a stable, sanitized code (no input content)."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def sanitize_string(value: str) -> str:
    """NFKC-normalize and drop forbidden control/format characters.

    Only for callers that explicitly want normalization; validation
    itself never rewrites a valid value.
    """
    normalized = unicodedata.normalize("NFKC", value)
    return "".join(
        ch for ch in normalized
        if ch not in _FORBIDDEN_FORMAT
        and (unicodedata.category(ch) != "Cc" or ch in _ALLOWED_CONTROLS)
    )


def _check_string(value: str, config: InputSecurityConfig) -> None:
    if len(value) > config.max_string_length:
        raise InputSecurityError("string_too_long")
    for ch in value:
        if ch in _FORBIDDEN_FORMAT:
            raise InputSecurityError("forbidden_unicode_control")
        if unicodedata.category(ch) == "Cs":  # lone surrogate
            raise InputSecurityError("invalid_unicode")
        if unicodedata.category(ch) == "Cc" and ch not in _ALLOWED_CONTROLS:
            raise InputSecurityError("forbidden_control_character")


def validate_value(value, config: InputSecurityConfig | None = None) -> None:
    """Validate a decoded JSON-like value against explicit limits."""
    config = config or InputSecurityConfig()
    nodes = 0
    stack: list[tuple[object, int]] = [(value, 0)]
    while stack:
        current, depth = stack.pop()
        nodes += 1
        if nodes > config.max_total_nodes:
            raise InputSecurityError("input_amplification")
        if depth > config.max_depth:
            raise InputSecurityError("nesting_too_deep")
        if current is None or isinstance(current, bool):
            continue
        if isinstance(current, str):
            _check_string(current, config)
        elif isinstance(current, int):
            if abs(current) > config.max_numeric_magnitude:
                raise InputSecurityError("numeric_out_of_range")
        elif isinstance(current, float):
            if not math.isfinite(current):
                raise InputSecurityError("numeric_not_finite")
            if abs(current) > config.max_numeric_magnitude:
                raise InputSecurityError("numeric_out_of_range")
        elif isinstance(current, dict):
            if len(current) > config.max_collection_items:
                raise InputSecurityError("collection_too_large")
            for key, item in current.items():
                if not isinstance(key, str):
                    raise InputSecurityError("invalid_key_type")
                _check_string(key, config)
                stack.append((item, depth + 1))
        elif isinstance(current, (list, tuple)):
            if len(current) > config.max_collection_items:
                raise InputSecurityError("collection_too_large")
            for item in current:
                stack.append((item, depth + 1))
        else:
            raise InputSecurityError("invalid_type")
