"""Validação de declarações do baseline (issue #129). Nada é inventado."""
from __future__ import annotations
import re
from datetime import datetime, timezone

_SECRET_KEY = re.compile(
    r"(secret|password|passwd|token|api[_-]?key|credential|private[_-]?key|"
    r"authorization|cookie|session)", re.IGNORECASE)
_SECRET_VALUE = re.compile(
    r"^(sk-|ghp_|github_pat_|AKIA|-----BEGIN|xox[baprs]-)", re.IGNORECASE)

def reject_secret_fields(payload, path="payload"):
    if isinstance(payload, dict):
        for key, value in payload.items():
            if _SECRET_KEY.search(str(key)):
                raise ValueError(f"secret-like field rejected: {path}.{key}")
            reject_secret_fields(value, f"{path}.{key}")
    elif isinstance(payload, (list, tuple)):
        for i, value in enumerate(payload):
            reject_secret_fields(value, f"{path}[{i}]")
    elif isinstance(payload, str) and _SECRET_VALUE.search(payload.strip()):
        raise ValueError(f"secret-like value rejected: {path}")
    return payload

def require(payload, *fields):
    missing = [f for f in fields
               if payload.get(f) is None or payload.get(f) == ""]
    if missing:
        raise ValueError(f"missing required fields: {', '.join(missing)}")

def positive_number(value, field, allow_zero=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number")
    if value < 0 or (value == 0 and not allow_zero):
        raise ValueError(f"{field} must be positive")
    return float(value)

def parse_datetime(value, field):
    if isinstance(value, datetime):
        dt = value
    else:
        try:
            dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"{field} must be ISO-8601") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)

def validate_allocation(raw, field="allocation"):
    if not isinstance(raw, dict):
        raise ValueError(f"{field} must be an object")
    require(raw, "limit", "unit")
    limit = positive_number(raw["limit"], f"{field}.limit")
    request = raw.get("request")
    if request is not None:
        request = positive_number(request, f"{field}.request", allow_zero=True)
        if request > limit:
            raise ValueError(f"{field}.request must not exceed limit")
    return {"request": request, "limit": limit, "unit": str(raw["unit"])}
