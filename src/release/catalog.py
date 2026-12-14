"""Declared V1.32 module catalog (issue #164).

This is a declared snapshot of where each V1.32 capability lives
(main, an open PR, or local staging) so the integration checklist
has something concrete to verify. It is NOT evidence: the gate
still requires fresh evidence per checklist item, and a module
declared "in_staging" can never pass the "merged" item until its
state is re-declared with evidence.
"""
from __future__ import annotations

# issue, name, area, declared state, critical for the release
MODULES = (
    (153, "IaC provider-neutral", "cloud", "merged", True),
    (154, "CI/CD pipeline", "deployment", "merged", True),
    (155, "Secrets & configuration", "security", "merged", True),
    (150, "Capacity planning", "scaling", "in_pr", True),
    (151, "Performance / load testing", "performance", "in_pr", True),
    (152, "Disaster recovery", "resilience", "in_staging", True),
    (156, "Networking", "cloud", "in_staging", True),
    (157, "Database services", "data", "in_staging", True),
    (158, "Cache, queue & workers", "scaling", "in_pr", True),
    (159, "Observability", "observability", "in_pr", True),
    (160, "Autoscaling", "scaling", "in_staging", True),
    (161, "Business continuity", "resilience", "in_staging", True),
    (162, "FinOps", "finops", "in_staging", True),
    (163, "Production readiness", "readiness", "in_staging", True),
    (164, "Final integration & release", "release", "in_staging", True),
)


def catalog() -> list[dict]:
    return [{"issue": i, "name": n, "area": a, "declared_state": s,
             "critical": c} for i, n, a, s, c in MODULES]
