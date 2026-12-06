"""Runtime configuration & secrets management.

V1.32 — Cloud & Deployment (ADR-019-001, issue #155).

This module is the single place where the process reads its runtime
configuration: environment profile, debug flag, secrets (API keys) and
feature flags. It exists so that a misconfigured deployment fails fast
at startup instead of running half-secured in production.

Design rules:

- Additive: the legacy ``src.config.settings.Settings`` is untouched.
  Nothing in this module runs at import time, so importing it never
  breaks the test suite.
- Explicit input: :func:`load_runtime_config` takes an optional mapping,
  so tests can build a config without touching ``os.environ``.
- Fail-closed: :func:`validate_runtime_config` lists every violation and
  :func:`ensure_runtime_config` raises on any of them. The deployment
  entrypoint (``python -m src.config.runtime``) runs this check before
  starting the server.
- No secret ever leaves this module in clear text: :func:`redact_mapping`
  and :func:`config_report` mask every value whose key looks sensitive.
  Only facts ("key is set") are reported, never values.

Secrets are read from environment variables only. They are never read
from files, never committed, and ``.env`` stays gitignored — the
``.env.example`` in the repo root carries placeholders only.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from typing import Mapping

# ---------------------------------------------------------------------------
# Environment profiles
# ---------------------------------------------------------------------------

ENVIRONMENT_DEVELOPMENT = "development"
ENVIRONMENT_TESTING = "testing"
ENVIRONMENT_STAGING = "staging"
ENVIRONMENT_PRODUCTION = "production"

ENVIRONMENTS = (
    ENVIRONMENT_DEVELOPMENT,
    ENVIRONMENT_TESTING,
    ENVIRONMENT_STAGING,
    ENVIRONMENT_PRODUCTION,
)

# Environments where an insecure configuration must stop the process.
STRICT_ENVIRONMENTS = (ENVIRONMENT_STAGING, ENVIRONMENT_PRODUCTION)

# ---------------------------------------------------------------------------
# Environment variable names
# ---------------------------------------------------------------------------

ENV_VAR_ENVIRONMENT = "ENVIRONMENT"
ENV_VAR_DEBUG = "DEBUG"
ENV_VAR_LLM_API_KEY = "LLM_API_KEY"
ENV_VAR_LLM_API_KEY_READONLY = "LLM_API_KEY_READONLY"
ENV_VAR_GROQ_API_KEY = "GROQ_API_KEY"
ENV_VAR_RATE_LIMIT_PER_MINUTE = "LLM_API_KEY_RATE_LIMIT_PER_MINUTE"
ENV_VAR_FEATURE_FLAGS = "LLM_FEATURE_FLAGS"

# V1.32 (#158) — cache/queue configuration (see
# docs/adr/ADR-019-005-cache-queue-async-processing.md). Backends are
# "memory" (default, zero infrastructure) or "redis" (local Redis
# container). The Redis URL may carry a password; it is never
# reported in clear text (see config_report).
ENV_VAR_CACHE_BACKEND = "LLM_CACHE_BACKEND"
ENV_VAR_QUEUE_BACKEND = "LLM_QUEUE_BACKEND"
ENV_VAR_REDIS_URL = "LLM_REDIS_URL"
ENV_VAR_CACHE_DEFAULT_TTL_SECONDS = "LLM_CACHE_DEFAULT_TTL_SECONDS"
ENV_VAR_CACHE_MAX_ENTRIES = "LLM_CACHE_MAX_ENTRIES"
ENV_VAR_WORKER_COUNT = "LLM_WORKER_COUNT"
ENV_VAR_QUEUE_MAX_DEPTH = "LLM_QUEUE_MAX_DEPTH"
ENV_VAR_JOB_MAX_RETRIES = "LLM_JOB_MAX_RETRIES"

DEFAULT_RATE_LIMIT_PER_MINUTE = 60

# Values that mean "no real secret was configured" (placeholders shipped
# in .env.example). A key holding one of these is treated as missing.
PLACEHOLDER_VALUES = frozenset(
    {
        "",
        "your_api_key_here",
        "your_key_here",
        "your_readonly_key_here",
        "your_groq_api_key_here",
        "change_me",
        "changeme",
        "placeholder",
    }
)

# ---------------------------------------------------------------------------
# Feature flags
# ---------------------------------------------------------------------------

# Flags that exist today. Every flag defaults to enabled; a flag only
# takes effect when it is explicitly set to false.
FEATURE_RATE_LIMITING = "rate_limiting"
FEATURE_AUDIT_LOGGING = "audit_logging"

KNOWN_FEATURE_FLAGS = (FEATURE_RATE_LIMITING, FEATURE_AUDIT_LOGGING)

# ---------------------------------------------------------------------------
# Secret redaction
# ---------------------------------------------------------------------------

# A key is sensitive when any of these substrings appears in its name
# (case-insensitive). This mirrors the key set already redacted from
# API error responses in ``src.api.error_handlers``.
SENSITIVE_KEY_SUBSTRINGS = (
    "password",
    "passwd",
    "pwd",
    "token",
    "api_key",
    "apikey",
    "secret",
    "authorization",
    "private_key",
    "database_url",
    "connection_string",
)

REDACTED = "***"


def is_sensitive_key(key: str) -> bool:
    """True when ``key`` looks like it holds secret material."""
    lowered = key.lower()
    return any(part in lowered for part in SENSITIVE_KEY_SUBSTRINGS)


def redact_value(key: str, value: object) -> object:
    """Return ``REDACTED`` for sensitive keys, the value unchanged otherwise."""
    if value is None:
        return None
    return REDACTED if is_sensitive_key(key) else value


def redact_mapping(mapping: Mapping[str, object]) -> dict[str, object]:
    """Return a copy of ``mapping`` with every sensitive value masked."""
    return {str(key): redact_value(str(key), value) for key, value in mapping.items()}


# ---------------------------------------------------------------------------
# Runtime configuration
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RuntimeConfig:
    """Validated snapshot of the process runtime configuration."""

    environment: str = ENVIRONMENT_DEVELOPMENT
    debug: bool = False
    llm_api_key: str | None = None
    llm_api_key_readonly: str | None = None
    groq_api_key: str | None = None
    rate_limit_per_minute: int = DEFAULT_RATE_LIMIT_PER_MINUTE
    feature_flags: dict[str, bool] = field(
        default_factory=lambda: {flag: True for flag in KNOWN_FEATURE_FLAGS}
    )
    # V1.32 (#158) — cache/queue. Defaults are the local, free ones.
    cache_backend: str = "memory"
    queue_backend: str = "memory"
    redis_url: str = "redis://localhost:6379/0"
    cache_default_ttl_seconds: int = 300
    cache_max_entries: int = 1000
    worker_count: int = 1
    queue_max_depth: int = 1000
    job_max_retries: int = 3

    def is_feature_enabled(self, flag: str) -> bool:
        """True when ``flag`` is enabled (unknown flags default to enabled)."""
        return self.feature_flags.get(flag, True)


def _parse_bool(raw: str | None, *, default: bool) -> bool:
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _parse_int(raw: str | None, *, default: int) -> int:
    if raw is None:
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


def _parse_feature_flags(raw: str | None) -> dict[str, bool]:
    """Parse ``LLM_FEATURE_FLAGS`` (``flag=true,other=false``).

    Unknown flag names are ignored (with no error) so a typo can never
    silently disable a control; known flags keep their default unless
    explicitly set.
    """
    flags = {flag: True for flag in KNOWN_FEATURE_FLAGS}
    if not raw:
        return flags
    for item in raw.split(","):
        item = item.strip()
        if not item or "=" not in item:
            continue
        name, _, value = item.partition("=")
        name = name.strip()
        if name in flags:
            flags[name] = value.strip().lower() in ("1", "true", "yes", "on")
    return flags


def _is_real_secret(value: str | None) -> bool:
    """True when ``value`` is a configured secret, not a placeholder."""
    if value is None:
        return False
    return value.strip().lower() not in PLACEHOLDER_VALUES


def load_runtime_config(env: Mapping[str, str] | None = None) -> RuntimeConfig:
    """Build a :class:`RuntimeConfig` from ``env`` (default: ``os.environ``).

    Invalid scalar values fall back to their defaults — the same lenient
    behaviour the V1.30 rate limiter already uses — so a typo degrades
    to the safe default instead of crashing the process. Hard
    requirements are enforced by :func:`validate_runtime_config`,
    not here.
    """
    source: Mapping[str, str] = os.environ if env is None else env
    return RuntimeConfig(
        environment=(source.get(ENV_VAR_ENVIRONMENT) or ENVIRONMENT_DEVELOPMENT).strip().lower(),
        debug=_parse_bool(source.get(ENV_VAR_DEBUG), default=False),
        llm_api_key=source.get(ENV_VAR_LLM_API_KEY),
        llm_api_key_readonly=source.get(ENV_VAR_LLM_API_KEY_READONLY),
        groq_api_key=source.get(ENV_VAR_GROQ_API_KEY),
        rate_limit_per_minute=_parse_int(
            source.get(ENV_VAR_RATE_LIMIT_PER_MINUTE),
            default=DEFAULT_RATE_LIMIT_PER_MINUTE,
        ),
        feature_flags=_parse_feature_flags(source.get(ENV_VAR_FEATURE_FLAGS)),
        # V1.32 (#158) — cache/queue. Unknown backend names fall back
        # to the safe default in validation; numbers fall back too.
        cache_backend=(
            source.get(ENV_VAR_CACHE_BACKEND) or "memory"
        ).strip().lower(),
        queue_backend=(
            source.get(ENV_VAR_QUEUE_BACKEND) or "memory"
        ).strip().lower(),
        redis_url=(source.get(ENV_VAR_REDIS_URL) or "").strip()
        or "redis://localhost:6379/0",
        cache_default_ttl_seconds=_parse_int(
            source.get(ENV_VAR_CACHE_DEFAULT_TTL_SECONDS), default=300
        ),
        cache_max_entries=_parse_int(
            source.get(ENV_VAR_CACHE_MAX_ENTRIES), default=1000
        ),
        worker_count=_parse_int(
            source.get(ENV_VAR_WORKER_COUNT), default=1
        ),
        queue_max_depth=_parse_int(
            source.get(ENV_VAR_QUEUE_MAX_DEPTH), default=1000
        ),
        job_max_retries=_parse_int(
            source.get(ENV_VAR_JOB_MAX_RETRIES), default=3
        ),
    )


def validate_runtime_config(config: RuntimeConfig) -> list[str]:
    """List every configuration violation in ``config`` (empty = valid).

    Rules (see ADR-019-001):

    - the environment must be a known profile;
    - staging/production must not run with ``debug`` on (debug exposes
      tracebacks and the interactive docs);
    - staging/production require a real ``LLM_API_KEY`` — without it the
      V1.30 auth fails closed with 503 on every request, so starting
      the process would only serve errors;
    - production additionally requires a real ``GROQ_API_KEY`` — the
      cognitive pipeline cannot run without its LLM provider;
    - the read-only key must differ from the full key, otherwise it
      silently grants the full execute scope (ADR-018-003);
    - the per-minute rate limit must be positive;
    - audit logging must stay enabled in staging/production — it is
      the governance control from V1.30 (#172).
    """
    violations: list[str] = []

    if config.environment not in ENVIRONMENTS:
        violations.append(
            f"unknown environment {config.environment!r}; "
            f"expected one of {', '.join(ENVIRONMENTS)}"
        )

    if config.environment in STRICT_ENVIRONMENTS:
        if config.debug:
            violations.append(
                f"debug must be off in {config.environment} "
                "(debug exposes tracebacks and interactive docs)"
            )
        if not _is_real_secret(config.llm_api_key):
            violations.append(
                f"{ENV_VAR_LLM_API_KEY} is required in {config.environment} "
                "(without it every /api/v1/* request returns 503)"
            )
        if not config.feature_flags.get(FEATURE_AUDIT_LOGGING, True):
            violations.append(
                f"feature flag {FEATURE_AUDIT_LOGGING}=false is not allowed in "
                f"{config.environment} (audit logging is a governance control)"
            )

    if config.environment == ENVIRONMENT_PRODUCTION:
        if not _is_real_secret(config.groq_api_key):
            violations.append(
                f"{ENV_VAR_GROQ_API_KEY} is required in production "
                "(the cognitive pipeline has no LLM provider without it)"
            )

    if (
        _is_real_secret(config.llm_api_key)
        and _is_real_secret(config.llm_api_key_readonly)
        and config.llm_api_key == config.llm_api_key_readonly
    ):
        violations.append(
            f"{ENV_VAR_LLM_API_KEY_READONLY} must differ from "
            f"{ENV_VAR_LLM_API_KEY} (same value silently grants full "
            "execute scope)"
        )

    if config.rate_limit_per_minute < 1:
        violations.append(
            f"{ENV_VAR_RATE_LIMIT_PER_MINUTE} must be positive, "
            f"got {config.rate_limit_per_minute}"
        )

    # V1.32 (#158) — cache/queue configuration (delegates to the
    # validated CacheConfig/QueueConfig contracts in src.cache.config).
    from src.cache.config import CacheConfig, QueueConfig

    violations.extend(
        CacheConfig(
            backend=config.cache_backend,
            redis_url=config.redis_url,
            default_ttl_seconds=config.cache_default_ttl_seconds,
            max_entries=config.cache_max_entries,
        ).validate()
    )
    violations.extend(
        QueueConfig(
            backend=config.queue_backend,
            redis_url=config.redis_url,
            worker_count=config.worker_count,
            max_depth=config.queue_max_depth,
            default_max_retries=config.job_max_retries,
        ).validate()
    )

    return violations


def ensure_runtime_config(config: RuntimeConfig) -> None:
    """Raise ``RuntimeError`` listing every violation, or return silently.

    This is the fail-closed gate: the deployment entrypoint calls it
    before starting the server.
    """
    violations = validate_runtime_config(config)
    if violations:
        joined = "; ".join(violations)
        raise RuntimeError(f"invalid runtime configuration: {joined}")


def config_report(config: RuntimeConfig) -> dict[str, object]:
    """Redacted startup report: facts about the config, never values."""
    return {
        "environment": config.environment,
        "debug": config.debug,
        "llm_api_key_set": _is_real_secret(config.llm_api_key),
        "llm_api_key_readonly_set": _is_real_secret(config.llm_api_key_readonly),
        "groq_api_key_set": _is_real_secret(config.groq_api_key),
        "rate_limit_per_minute": config.rate_limit_per_minute,
        "feature_flags": dict(config.feature_flags),
        # V1.32 (#158) — cache/queue facts only. The Redis URL is
        # never reported (it may carry a password); only "set" is.
        "cache_backend": config.cache_backend,
        "queue_backend": config.queue_backend,
        "redis_url_set": bool(config.redis_url),
        "worker_count": config.worker_count,
        "queue_max_depth": config.queue_max_depth,
        "violations": validate_runtime_config(config),
    }


def main(argv: list[str] | None = None) -> int:
    """Startup gate: ``python -m src.config.runtime [--strict]``.

    Prints the redacted config report and exits 0 when the config is
    valid. In development/testing an invalid config only warns (exit 0)
    so local work is not blocked; ``--strict`` (used by CI and by the
    Docker entrypoint) turns any violation into exit 1.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    strict = "--strict" in args

    config = load_runtime_config()
    report = config_report(config)
    violations: list[str] = report["violations"]  # type: ignore[assignment]

    print("runtime configuration:")
    for key, value in report.items():
        if key == "violations":
            continue
        print(f"  {key}: {value}")
    if violations:
        print("violations:")
        for violation in violations:
            print(f"  - {violation}")
    else:
        print("violations: none")

    if violations and (strict or config.environment in STRICT_ENVIRONMENTS):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
