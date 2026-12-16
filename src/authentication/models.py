"""Authentication baseline models (issue #92).

Only references are handled here: credential values, passwords and tokens
never enter this module, its store, its events or its reports.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

SECRET_HINTS = ("secret", "password", "passwd", "token", "api_key", "apikey",
                "credential_value", "private_key", "authorization")
# Reference-only field names are allowed (they carry no value).
ALLOWED_REF_FIELDS = {"credential_reference", "secret_reference",
                      "config_reference", "token_reference"}
METHODS = ("api_key", "bearer_token", "session", "oauth2", "mtls")
PRINCIPAL_TYPES = ("human", "service", "workload", "ci_cd")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def reject_secrets(obj, path: str = "") -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            name = str(key).lower()
            if name not in ALLOWED_REF_FIELDS and any(
                    hint in name for hint in SECRET_HINTS) \
                    and value not in (None, "", False):
                raise ValueError(f"secret-like field rejected: {path}{key}")
            reject_secrets(value, path + str(key) + ".")
    elif isinstance(obj, (list, tuple)):
        for item in obj:
            reject_secrets(item, path)


def _parse_dt(value):
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


@dataclass(frozen=True)
class Identity:
    """A principal as resolved by an external verifier. No credentials."""
    principal_id: str
    principal_type: str = "service"
    display_name: str = ""
    enabled: bool = True
    expires_at: datetime | None = None

    def __post_init__(self):
        if not self.principal_id.strip():
            raise ValueError("principal_id is required")
        if self.principal_type not in PRINCIPAL_TYPES:
            raise ValueError(f"unknown principal_type: {self.principal_type}")
        object.__setattr__(self, "expires_at", _parse_dt(self.expires_at))

    def is_expired(self, now: datetime | None = None) -> bool:
        return self.expires_at is not None and self.expires_at <= (now or utcnow())

    def to_dict(self) -> dict:
        return {"principal_id": self.principal_id,
                "principal_type": self.principal_type,
                "display_name": self.display_name,
                "enabled": self.enabled,
                "expires_at": self.expires_at.isoformat() if self.expires_at else None}


@dataclass(frozen=True)
class AuthenticationContext:
    principal_id: str
    authenticated: bool
    auth_method: str
    issued_at: datetime
    expires_at: datetime | None = None
    principal_type: str = "service"

    def is_expired(self, now: datetime | None = None) -> bool:
        return self.expires_at is not None and self.expires_at <= (now or utcnow())

    def to_dict(self) -> dict:
        return {"principal_id": self.principal_id,
                "authenticated": self.authenticated,
                "auth_method": self.auth_method,
                "principal_type": self.principal_type,
                "issued_at": self.issued_at.isoformat(),
                "expires_at": self.expires_at.isoformat() if self.expires_at else None}


@dataclass(frozen=True)
class CredentialPresentation:
    """What a client presents, by reference only.

    ``credential_reference`` is an opaque handle the injected verifier
    resolves outside this module (secret store, IdP, existing API-key
    check). The credential value itself is never passed in.
    """
    method: str
    credential_reference: str = ""

    def __post_init__(self):
        if self.method not in METHODS:
            raise ValueError(f"unknown auth method: {self.method}")


@dataclass
class AuthMethodDeclaration:
    method: str
    declared_by: str
    config_reference: str = ""       # externalized config, by reference
    expiry_policy_hours: float | None = None
    approved_by: str = ""
    substitutable: bool = True       # verifier is injected, never hard-coded

    def __post_init__(self):
        if self.method not in METHODS:
            raise ValueError(f"unknown auth method: {self.method}")
        if not self.declared_by.strip():
            raise ValueError("declared_by is required")
        if self.expiry_policy_hours is not None and self.expiry_policy_hours <= 0:
            raise ValueError("expiry_policy_hours must be positive")


@dataclass
class EndpointProtection:
    path: str
    protected: bool
    declared_by: str
    public_justification: str = ""
    methods: tuple = field(default_factory=tuple)

    def __post_init__(self):
        if not self.path.startswith("/"):
            raise ValueError("path must start with /")
        if not self.declared_by.strip():
            raise ValueError("declared_by is required")
        for method in self.methods:
            if method not in METHODS:
                raise ValueError(f"unknown auth method: {method}")
        self.methods = tuple(self.methods)
