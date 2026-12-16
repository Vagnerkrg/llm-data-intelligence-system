"""Typed configuration + secrets separation (issue #95).

Secrets are wrapped so repr/str/format/JSON-ish rendering never disclose
them; reveal() is the single explicit escape hatch for the consuming code.
Error messages carry field names only, never values.
"""
from __future__ import annotations

import hmac
import os
import re
from dataclasses import dataclass, field
from typing import Any, Mapping, Protocol, Sequence

CATEGORIES = ("public", "private", "secret")
TYPES = ("str", "int", "float", "bool")
_PLACEHOLDERS = {
    "", "changeme", "change-me", "change_me", "example", "placeholder",
    "replace-me", "replace_me", "todo", "xxx", "your-api-key",
    "your_api_key", "secret", "password", "test",
}
_SENSITIVE_KEY = re.compile(
    r"(api[_-]?key|access[_-]?token|auth|credential|password|passwd|"
    r"private[_-]?key|secret|token)", re.IGNORECASE)


class ConfigError(ValueError):
    """Fail-fast configuration error; message contains names only."""


class SecretValue:
    """Opaque secret wrapper. Never renders its value."""

    __slots__ = ("_value",)

    def __init__(self, value: str):
        if not isinstance(value, str) or not value:
            raise ConfigError("secret value must be a non-empty string")
        self._value = value

    def reveal(self) -> str:
        return self._value

    def __repr__(self) -> str:
        return "SecretValue(***)"

    __str__ = __repr__

    def __format__(self, spec: str) -> str:
        return "***"

    def __bool__(self) -> bool:
        return True

    def __eq__(self, other: Any) -> bool:
        if isinstance(other, SecretValue):
            return hmac.compare_digest(self._value, other._value)
        return NotImplemented

    __hash__ = None  # type: ignore[assignment]


@dataclass(frozen=True)
class ConfigField:
    name: str
    env_name: str
    category: str = "public"
    value_type: str = "str"
    required: bool = False
    default: Any = None
    allowed_values: tuple = ()
    minimum: float | None = None
    maximum: float | None = None
    min_length: int = 0

    def __post_init__(self):
        if self.category not in CATEGORIES:
            raise ConfigError(f"{self.name}: unknown category")
        if self.value_type not in TYPES:
            raise ConfigError(f"{self.name}: unknown value_type")
        if self.category == "secret":
            if self.default is not None:
                raise ConfigError(f"{self.name}: secrets have no defaults")
            if self.value_type != "str":
                raise ConfigError(f"{self.name}: secrets are strings")
        if not re.fullmatch(r"[A-Z][A-Z0-9_]*", self.env_name or ""):
            raise ConfigError(f"{self.name}: invalid env_name")


class ConfigProvider(Protocol):
    def get(self, env_name: str) -> str | None: ...


class MappingProvider:
    """Local/test provider over an injected mapping (never real secrets
    in tests: use clearly fake values)."""

    def __init__(self, values: Mapping[str, str]):
        self._values = dict(values)

    def get(self, env_name: str) -> str | None:
        return self._values.get(env_name)


class EnvironmentProvider:
    """Reads only the names requested, from an injected environ mapping
    (defaults to os.environ at call time)."""

    def __init__(self, environ: Mapping[str, str] | None = None):
        self._environ = environ

    def get(self, env_name: str) -> str | None:
        source = os.environ if self._environ is None else self._environ
        return source.get(env_name)


class ChainProvider:
    """First hit wins; lets a future secret provider slot in without
    touching application code (dependency injection preserved)."""

    def __init__(self, providers: Sequence[ConfigProvider]):
        self._providers = tuple(providers)

    def get(self, env_name: str) -> str | None:
        for provider in self._providers:
            value = provider.get(env_name)
            if value is not None:
                return value
        return None


def _coerce(spec: ConfigField, raw: str) -> Any:
    if spec.value_type == "str":
        return raw
    if spec.value_type == "bool":
        lowered = raw.strip().lower()
        if lowered in ("true", "1", "yes", "on"):
            return True
        if lowered in ("false", "0", "no", "off"):
            return False
        raise ConfigError(f"{spec.name}: invalid boolean")
    try:
        return int(raw) if spec.value_type == "int" else float(raw)
    except ValueError:
        raise ConfigError(f"{spec.name}: invalid {spec.value_type}") from None


@dataclass
class LoadedConfig:
    values: dict = field(default_factory=dict)  # public/private, typed
    secrets: dict = field(default_factory=dict)  # name -> SecretValue

    def public_view(self) -> dict:
        """Safe for API/logs: public+private values, secrets masked."""
        view = dict(self.values)
        view.update({name: "***" for name in self.secrets})
        return view


class TypedConfigLoader:
    def __init__(self, provider: ConfigProvider,
                 min_secret_length: int = 16):
        self.provider = provider
        self.min_secret_length = min_secret_length

    def load(self, specs: Sequence[ConfigField]) -> LoadedConfig:
        errors: list[str] = []
        loaded = LoadedConfig()
        seen: set[str] = set()
        for spec in specs:
            if spec.name in seen:
                errors.append(f"{spec.name}: duplicate field")
                continue
            seen.add(spec.name)
            raw = self.provider.get(spec.env_name)
            if raw is None or raw == "":
                if spec.required:
                    errors.append(f"{spec.name}: required value missing")
                elif spec.default is not None:
                    loaded.values[spec.name] = spec.default
                continue
            if spec.category == "secret":
                if raw.strip().lower() in _PLACEHOLDERS:
                    errors.append(f"{spec.name}: placeholder secret")
                elif len(raw) < max(spec.min_length,
                                    self.min_secret_length):
                    errors.append(f"{spec.name}: secret too short")
                else:
                    loaded.secrets[spec.name] = SecretValue(raw)
                continue
            try:
                value = _coerce(spec, raw)
            except ConfigError as exc:
                errors.append(str(exc))
                continue
            if spec.allowed_values and value not in spec.allowed_values:
                errors.append(f"{spec.name}: value not allowed")
            elif isinstance(value, (int, float)) and not isinstance(
                    value, bool):
                if spec.minimum is not None and value < spec.minimum:
                    errors.append(f"{spec.name}: below minimum")
                elif spec.maximum is not None and value > spec.maximum:
                    errors.append(f"{spec.name}: above maximum")
                else:
                    loaded.values[spec.name] = value
            elif isinstance(value, str) and len(value) < spec.min_length:
                errors.append(f"{spec.name}: value too short")
            else:
                loaded.values[spec.name] = value
        if errors:
            raise ConfigError("; ".join(errors))
        return loaded


def is_sensitive_key(key: str) -> bool:
    return bool(_SENSITIVE_KEY.search(key or ""))


def redact(value: Any, known_secrets: Sequence[str] = ()) -> Any:
    """Deep-redact mappings/sequences/strings for logs, traces, metrics
    labels and API responses. Sensitive keys are masked wholesale."""
    if isinstance(value, SecretValue):
        return "***"
    if isinstance(value, Mapping):
        return {key: ("***" if is_sensitive_key(str(key))
                      else redact(item, known_secrets))
                for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(item, known_secrets) for item in value]
    if isinstance(value, str):
        return redact_text(value, known_secrets)
    return value


_PATTERNS = (
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-]+"), "Bearer ***"),
    (re.compile(r"(?i)\b(api[_-]?key|access[_-]?token|password|passwd|"
                r"secret|token)(\s*[:=]\s*)\S+"), r"\1\2***"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "***"),
)


def redact_text(text: str, known_secrets: Sequence[str] = ()) -> str:
    result = text
    for secret in known_secrets:
        if secret:
            result = result.replace(secret, "***")
    for pattern, replacement in _PATTERNS:
        result = pattern.sub(replacement, result)
    return result


def safe_exception_message(exc: BaseException,
                           known_secrets: Sequence[str] = ()) -> str:
    return redact_text(f"{type(exc).__name__}: {exc}", known_secrets)


_SCAN_RULES = (
    ("private_key_marker",
     re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("bearer_token", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-]{8,}")),
    ("sensitive_assignment",
     re.compile(r"(?i)\b(api[_-]?key|access[_-]?token|password|passwd|"
                r"secret|token)\s*[:=]\s*['\"][^'\"]{8,}['\"]")),
    ("env_assignment",
     re.compile(r"(?m)^[A-Z0-9_]*(API_KEY|TOKEN|SECRET|PASSWORD)"
                r"[A-Z0-9_]*=\S{8,}$")),
)


def scan_for_leakage(text: str) -> list[dict]:
    """Commit/fixture protection scan. Findings carry rule + line only;
    the matched value is never returned or stored."""
    findings = []
    for rule, pattern in _SCAN_RULES:
        for match in pattern.finditer(text or ""):
            line = text.count("\n", 0, match.start()) + 1
            findings.append({"rule": rule, "line": line})
    return sorted(findings, key=lambda f: (f["line"], f["rule"]))
