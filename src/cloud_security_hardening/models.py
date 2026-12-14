"""Validation helpers (issue #130). Declared data only; no secret values."""
from __future__ import annotations
import re
from datetime import datetime, timezone

_SECRET_FIELD = re.compile(
    r"(secret|password|passwd|token|api[_-]?key|private[_-]?key|credential_value)",
    re.IGNORECASE)
# Boolean posture flags are not secret values.
_ALLOWED_BOOL_FIELDS = {"secrets_in_logs", "secret_scanning_enabled",
                        "secret_rotation_days", "credential_rotation_days",
                        "key_rotation_days"}

def reject_secret_fields(payload, _path=""):
    if isinstance(payload, dict):
        for key, value in payload.items():
            name = str(key)
            if name not in _ALLOWED_BOOL_FIELDS and _SECRET_FIELD.search(name) \
                    and name not in ("secret_compromise", "secret_scan"):
                raise ValueError(f"secret-like field rejected: {_path}{name}")
            reject_secret_fields(value, f"{_path}{name}.")
    elif isinstance(payload, (list, tuple)):
        for item in payload:
            reject_secret_fields(item, _path)
    return payload

def require(payload, fields):
    missing = [f for f in fields
               if payload.get(f) is None or payload.get(f) == ""]
    if missing:
        raise ValueError(f"missing required fields: {', '.join(missing)}")

def parse_time(value):
    if isinstance(value, datetime):
        dt = value
    else:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)

def now_utc():
    return datetime.now(timezone.utc)
