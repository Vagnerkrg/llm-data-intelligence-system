"""Provider-neutral drift detection.

V1.32 — Cloud & Deployment (ADR-019-002, issue #153).

Drift is the gap between what the infrastructure declares and what is
actually running. A managed cloud can drift in ways this module cannot
see (that needs the provider API — issue #156), but the drift that
matters most in a provider-neutral deployment is already visible
locally: the image that was declared vs. the one deployed, the
environment profile, the replica count, the resource requests, the
rate limit and the feature flags.

Design rules:

- Pure data in, pure data out: :func:`detect_drift` compares two
  frozen dataclasses and returns a :class:`DriftReport`. No I/O, no
  network, no provider SDK — so the checker is unit-testable and runs
  identically in CI, in a container and on a laptop.
- Honest unknowns: :class:`ObservedState` fields are ``None`` when the
  running process cannot observe them (a process cannot see its own
  image tag or replica count from environment variables). Unknown
  fields are skipped, never assumed to match.
- Severity is about blast radius: a different environment profile or
  image is critical (the wrong code or the wrong safety rules are
  live); replicas, resources, rate limit and flags are warnings
  (behaviour changes, but the same code and profile are running).

Sources of truth:

- declared state comes from ``k8s/deployment.yaml`` (image, replicas,
  resources, literal env values) via
  :func:`declared_from_deployment_manifest`;
- observed state comes from the process environment via
  :func:`observed_from_environment` (``ENVIRONMENT``,
  ``LLM_API_KEY_RATE_LIMIT_PER_MINUTE``, ``LLM_FEATURE_FLAGS``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

import yaml

from src.config.runtime import (
    ENV_VAR_ENVIRONMENT,
    ENV_VAR_FEATURE_FLAGS,
    ENV_VAR_RATE_LIMIT_PER_MINUTE,
    _parse_feature_flags,
    _parse_int,
    DEFAULT_RATE_LIMIT_PER_MINUTE,
)

# ---------------------------------------------------------------------------
# Severity
# ---------------------------------------------------------------------------

SEVERITY_CRITICAL = "critical"
SEVERITY_WARNING = "warning"

SEVERITIES = (SEVERITY_CRITICAL, SEVERITY_WARNING)

# A different image or environment profile means different code or
# different safety rules are live.
CRITICAL_FIELDS = frozenset({"image", "environment"})


# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DeclaredState:
    """What the infrastructure declares (manifests, config)."""

    image: str | None = None
    environment: str | None = None
    replicas: int | None = None
    cpu_request: str | None = None
    memory_request: str | None = None
    rate_limit_per_minute: int | None = None
    feature_flags: Mapping[str, bool] = field(default_factory=dict)


@dataclass(frozen=True)
class ObservedState:
    """What is actually running. ``None`` means 'cannot be observed'."""

    image: str | None = None
    environment: str | None = None
    replicas: int | None = None
    cpu_request: str | None = None
    memory_request: str | None = None
    rate_limit_per_minute: int | None = None
    feature_flags: Mapping[str, bool] = field(default_factory=dict)


@dataclass(frozen=True)
class DriftItem:
    """One field where declared and observed disagree."""

    field: str
    declared: object
    observed: object
    severity: str

    def to_dict(self) -> dict[str, object]:
        return {
            "field": self.field,
            "declared": self.declared,
            "observed": self.observed,
            "severity": self.severity,
        }


@dataclass(frozen=True)
class DriftReport:
    """Result of a drift check."""

    items: tuple[DriftItem, ...] = ()

    @property
    def has_drift(self) -> bool:
        return len(self.items) > 0

    @property
    def critical_count(self) -> int:
        return sum(1 for item in self.items if item.severity == SEVERITY_CRITICAL)

    def to_dict(self) -> dict[str, object]:
        return {
            "has_drift": self.has_drift,
            "critical_count": self.critical_count,
            "items": [item.to_dict() for item in self.items],
        }


# ---------------------------------------------------------------------------
# Detection
# ---------------------------------------------------------------------------

_COMPARABLE_FIELDS = (
    "image",
    "environment",
    "replicas",
    "cpu_request",
    "memory_request",
    "rate_limit_per_minute",
)


def detect_drift(declared: DeclaredState, observed: ObservedState) -> DriftReport:
    """Compare declared vs. observed state.

    Fields the process cannot observe (``None`` on the observed side)
    are skipped. Feature flags are compared key by key: a flag present
    on one side and absent on the other counts as drift.
    """
    items: list[DriftItem] = []

    for name in _COMPARABLE_FIELDS:
        declared_value = getattr(declared, name)
        observed_value = getattr(observed, name)
        if observed_value is None or declared_value is None:
            continue
        if declared_value != observed_value:
            items.append(
                DriftItem(
                    field=name,
                    declared=declared_value,
                    observed=observed_value,
                    severity=(
                        SEVERITY_CRITICAL
                        if name in CRITICAL_FIELDS
                        else SEVERITY_WARNING
                    ),
                )
            )

    # Feature flags: an empty observed mapping means "nothing was
    # observed", so no flag is compared. A flag present on the observed
    # side is compared against the declaration: a different value, or a
    # flag the declaration does not know at all, is drift. A declared
    # flag absent from the observed side was simply not observed.
    declared_flags = dict(declared.feature_flags)
    observed_flags = dict(observed.feature_flags)
    for flag in sorted(observed_flags):
        if flag not in declared_flags or declared_flags[flag] != observed_flags[flag]:
            items.append(
                DriftItem(
                    field=f"feature_flag:{flag}",
                    declared=declared_flags.get(flag),
                    observed=observed_flags[flag],
                    severity=SEVERITY_WARNING,
                )
            )

    return DriftReport(items=tuple(items))


# ---------------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------------


def declared_from_deployment_manifest(path: str | Path) -> DeclaredState:
    """Read the declared state out of a Kubernetes Deployment manifest.

    Only literal values are read: env entries that come from a
    ConfigMap/Secret reference (``valueFrom``) cannot be resolved from
    the file alone and are left as ``None``.
    """
    with open(path, encoding="utf-8") as handle:
        manifest = yaml.safe_load(handle)

    spec = manifest["spec"]["template"]["spec"]
    container = spec["containers"][0]
    resources = container.get("resources", {})
    requests = resources.get("requests", {})

    literal_env: dict[str, str] = {}
    for entry in container.get("env", []):
        if "value" in entry:
            literal_env[entry["name"]] = entry["value"]

    return DeclaredState(
        image=container.get("image"),
        environment=literal_env.get(ENV_VAR_ENVIRONMENT),
        replicas=manifest["spec"].get("replicas"),
        cpu_request=requests.get("cpu"),
        memory_request=requests.get("memory"),
        rate_limit_per_minute=_parse_int(
            literal_env.get(ENV_VAR_RATE_LIMIT_PER_MINUTE),
            default=DEFAULT_RATE_LIMIT_PER_MINUTE,
        )
        if ENV_VAR_RATE_LIMIT_PER_MINUTE in literal_env
        else None,
        feature_flags=_parse_feature_flags(
            literal_env.get(ENV_VAR_FEATURE_FLAGS)
        ),
    )


def observed_from_environment(env: Mapping[str, str] | None = None) -> ObservedState:
    """Read the observed state out of the process environment.

    The image tag, replica count and resource requests are not visible
    to the process, so they stay ``None`` and are skipped by
    :func:`detect_drift`.
    """
    import os

    source: Mapping[str, str] = os.environ if env is None else env
    return ObservedState(
        environment=source.get(ENV_VAR_ENVIRONMENT),
        rate_limit_per_minute=_parse_int(
            source.get(ENV_VAR_RATE_LIMIT_PER_MINUTE),
            default=DEFAULT_RATE_LIMIT_PER_MINUTE,
        )
        if ENV_VAR_RATE_LIMIT_PER_MINUTE in source
        else None,
        feature_flags=_parse_feature_flags(source.get(ENV_VAR_FEATURE_FLAGS)),
    )
