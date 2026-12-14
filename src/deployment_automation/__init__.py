"""Automação segura de deployment (issue #126)."""
from .config import AutomationConfig
from .core import DeploymentRequest, build_plan, idempotency_key
from .platform import DeploymentAutomation
__all__ = ["AutomationConfig", "DeploymentRequest", "DeploymentAutomation",
           "build_plan", "idempotency_key"]
