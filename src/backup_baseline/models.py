"""Modelos/validação do baseline (issue #128).

Nada aqui executa backup/restore, lê dados ou segredos: só registra
declarações do operador e avalia cobertura do baseline.
"""
from __future__ import annotations
import re
from datetime import datetime, timezone

_SECRET_KEYS = ("secret", "password", "passwd", "token", "api_key", "apikey",
                "credential", "private_key", "access_key")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")

def reject_secret_fields(payload, _path=""):
    if isinstance(payload, dict):
        for key, value in payload.items():
            lk = str(key).lower()
            if any(s in lk for s in _SECRET_KEYS) and lk not in (
                    "contains_secrets", "secrets_excluded"):
                raise ValueError(f"secret-like field rejected: {_path}{key}")
            reject_secret_fields(value, f"{_path}{key}.")
    elif isinstance(payload, (list, tuple)):
        for i, value in enumerate(payload):
            reject_secret_fields(value, f"{_path}{i}.")

def parse_ts(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be an ISO-8601 timestamp string")
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} is not a valid ISO-8601 timestamp") from exc
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

def require(payload, field):
    value = payload.get(field)
    if value is None or (isinstance(value, str) and not value.strip()):
        raise ValueError(f"{field} is required")
    return value

def positive_number(payload, field, required=True):
    value = payload.get(field)
    if value is None:
        if required:
            raise ValueError(f"{field} is required")
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        raise ValueError(f"{field} must be a positive number")
    return float(value)

def valid_sha256(value):
    return isinstance(value, str) and bool(_SHA256.match(value.strip().lower()))
