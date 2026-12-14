"""Declared secret references. A reference is an opaque pointer such as
``secret-store://llm/production/api-key`` or an environment variable
NAME. Anything that looks like an actual value is rejected."""
from __future__ import annotations
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .config import CRITICALITIES, ENVIRONMENTS, SOURCE_KINDS

FORBIDDEN_FIELDS = {
    "value", "secret", "secret_value", "password", "passwd", "token",
    "token_value", "api_key", "apikey", "credential", "credentials",
    "private_key", "access_key", "auth", "authorization",
}
# Prefixes of well-known credential formats: a "reference" starting with
# one of these is almost certainly a leaked value, not a pointer.
_VALUE_PREFIXES = ("sk-", "ghp_", "gho_", "github_pat_", "xoxb-", "xoxp-",
                   "AKIA", "-----BEGIN", "eyJ")
_NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]{1,80}$")
_REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/@-]{1,200}$")

def reject_secret_fields(payload, path=""):
    if isinstance(payload, dict):
        for key, val in payload.items():
            if str(key).lower() in FORBIDDEN_FIELDS:
                raise ValueError(
                    f"field {path + str(key)!r} may carry a secret value; "
                    "only references are accepted")
            reject_secret_fields(val, path + str(key) + ".")
    elif isinstance(payload, (list, tuple)):
        for item in payload:
            reject_secret_fields(item, path)

def _parse_dt(value, field_name):
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        try:
            dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            raise ValueError(f"{field_name} must be an ISO-8601 datetime")
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

@dataclass
class SecretReference:
    name: str                 # e.g. LLM_API_KEY (the variable NAME)
    environment: str
    reference: str            # opaque pointer, never the value
    source_kind: str
    owner: str
    purpose: str
    criticality: str = "high"
    consumers: list = field(default_factory=list)
    issued_at: datetime | None = None
    last_rotated_at: datetime | None = None
    expires_at: datetime | None = None
    rotation_interval_days: float | None = None
    declared_at: datetime | None = None
    compromised: bool = False

    @classmethod
    def from_payload(cls, payload):
        if not isinstance(payload, dict):
            raise ValueError("payload must be an object")
        reject_secret_fields(payload)
        name = str(payload.get("name", "")).strip()
        if not _NAME_RE.match(name):
            raise ValueError("name must be an UPPER_SNAKE_CASE variable name")
        env = str(payload.get("environment", "")).strip().lower()
        if env not in ENVIRONMENTS:
            raise ValueError(f"environment must be one of {ENVIRONMENTS}")
        reference = str(payload.get("reference", "")).strip()
        if not reference or not _REF_RE.match(reference) or "=" in reference:
            raise ValueError("reference must be an opaque pointer, not a value")
        if reference.startswith(_VALUE_PREFIXES) or len(reference) > 120:
            raise ValueError("reference looks like a secret value; refused")
        source = str(payload.get("source_kind", "")).strip().lower()
        if source not in SOURCE_KINDS:
            raise ValueError(f"source_kind must be one of {SOURCE_KINDS}")
        owner = str(payload.get("owner", "")).strip()
        purpose = str(payload.get("purpose", "")).strip()
        if not owner or not purpose:
            raise ValueError("owner and purpose are required")
        criticality = str(payload.get("criticality", "high")).strip().lower()
        if criticality not in CRITICALITIES:
            raise ValueError(f"criticality must be one of {CRITICALITIES}")
        interval = payload.get("rotation_interval_days")
        if interval is not None and float(interval) <= 0:
            raise ValueError("rotation_interval_days must be positive")
        return cls(
            name=name, environment=env, reference=reference,
            source_kind=source, owner=owner, purpose=purpose,
            criticality=criticality,
            consumers=[str(c) for c in payload.get("consumers", [])],
            issued_at=_parse_dt(payload.get("issued_at"), "issued_at"),
            last_rotated_at=_parse_dt(payload.get("last_rotated_at"),
                                      "last_rotated_at"),
            expires_at=_parse_dt(payload.get("expires_at"), "expires_at"),
            rotation_interval_days=(float(interval)
                                    if interval is not None else None),
            declared_at=_parse_dt(payload.get("declared_at"), "declared_at"),
            compromised=bool(payload.get("compromised", False)),
        )

    def to_dict(self):
        def iso(dt):
            return dt.isoformat() if dt else None
        return {
            "name": self.name, "environment": self.environment,
            "reference": self.reference, "source_kind": self.source_kind,
            "owner": self.owner, "purpose": self.purpose,
            "criticality": self.criticality, "consumers": self.consumers,
            "issued_at": iso(self.issued_at),
            "last_rotated_at": iso(self.last_rotated_at),
            "expires_at": iso(self.expires_at),
            "rotation_interval_days": self.rotation_interval_days,
            "declared_at": iso(self.declared_at),
            "compromised": self.compromised,
        }
