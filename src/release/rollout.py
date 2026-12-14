"""Declared rollout / rollback plan (V1.32 #164).

A plan document, never an executor: steps and rollback triggers
come from operator declarations. A trigger without a declared
threshold is reported as "insufficient data" instead of inventing
a number, and nothing here deploys or rolls anything back.
"""
from __future__ import annotations

DEFAULT_STEPS = (
    ("preflight", "Release gate READY with fresh evidence"),
    ("tag", "Create git tag v{version} from the validated main"),
    ("staging", "Deploy the release candidate to staging, smoke test"),
    ("canary", "Shift a declared share of traffic, watch SLOs"),
    ("full", "Complete the rollout when canary evidence passes"),
    ("post_release", "Post-release health/API/observability checks"),
)
ROLLBACK_TRIGGERS = ("error_rate", "p95_latency_ms", "health_failures")


def rollout_plan(version: str, thresholds: dict | None = None) -> dict:
    thresholds = thresholds or {}
    triggers = {}
    for name in ROLLBACK_TRIGGERS:
        value = thresholds.get(name)
        triggers[name] = value if isinstance(value, (int, float)) else "insufficient data"
    return {
        "version": version,
        "steps": [{"step": s, "detail": d.format(version=version)}
                  for s, d in DEFAULT_STEPS],
        "rollback": {
            "action": "Redeploy the previous tagged release; never edit "
                      "the failed tag in place",
            "triggers": triggers,
            "requires_human_approval": True,
        },
        "executes_anything": False,
        "cost": 0.0,
    }
