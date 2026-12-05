"""Deployment package (V1.32 — Cloud & Deployment)."""

from src.deployment.drift import (
    DeclaredState,
    DriftItem,
    DriftReport,
    ObservedState,
    declared_from_deployment_manifest,
    detect_drift,
    observed_from_environment,
)
from src.deployment.notifications import (
    DEPLOYMENT_EVENTS,
    emit_deployment_event,
)
from src.deployment.post_deploy import (
    CheckResult,
    MetricSnapshot,
    PostDeployReport,
    Thresholds,
    validate_post_deploy,
)
from src.deployment.promotion import (
    Artifact,
    Promotion,
    PromotionLog,
)

__all__ = [
    "Artifact",
    "CheckResult",
    "DEPLOYMENT_EVENTS",
    "DeclaredState",
    "DriftItem",
    "DriftReport",
    "MetricSnapshot",
    "ObservedState",
    "PostDeployReport",
    "Promotion",
    "PromotionLog",
    "Thresholds",
    "declared_from_deployment_manifest",
    "detect_drift",
    "emit_deployment_event",
    "observed_from_environment",
    "validate_post_deploy",
]
