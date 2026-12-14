"""Declared IaC model constants and secret-field rejection (issue #131)."""
from __future__ import annotations
import re

MODULE_CATEGORIES = (
    "network", "compute", "containers", "storage", "database",
    "iam", "secrets_references", "monitoring", "deployment",
)
ENVIRONMENTS = ("development", "staging", "production")
STRICT_ENVIRONMENTS = ("staging", "production")
PLAN_ACTIONS = ("create", "update", "delete", "replace", "no_op")
VALIDATION_KINDS = ("syntax", "configuration", "security", "policy")
REQUIRED_TAGS = ("environment", "service", "owner")
NAME_RE = re.compile(r"^[a-z][a-z0-9-]{1,62}$")
_SECRET_KEYS = ("secret_value", "password", "passwd", "token", "api_key",
                "private_key", "credential", "access_key")

def reject_secret_fields(payload, path=""):
    """Raise ValueError if any key looks like it carries a secret value."""
    if isinstance(payload, dict):
        for key, value in payload.items():
            lowered = str(key).lower()
            if any(marker in lowered for marker in _SECRET_KEYS):
                raise ValueError(f"secret-like field rejected: {path}{key}")
            reject_secret_fields(value, f"{path}{key}.")
    elif isinstance(payload, (list, tuple)):
        for item in payload:
            reject_secret_fields(item, path)
    return payload
