"""Public beta hosting readiness (issue #239)."""

from src.hosting.beta import (
    HEALTH_PATH,
    PWA_PATH,
    REQUIRED_SECRET_NAMES,
    TARGET_KINDS,
    BetaTarget,
    redeploy_plan,
)

__all__ = [
    "HEALTH_PATH",
    "PWA_PATH",
    "REQUIRED_SECRET_NAMES",
    "TARGET_KINDS",
    "BetaTarget",
    "redeploy_plan",
]
