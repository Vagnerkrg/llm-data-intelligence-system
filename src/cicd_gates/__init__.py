"""CI/CD gate inventory and validation (issue #123).

The pipeline already exists (.github/workflows/ci-cd.yml, issue #154);
this package only inventories and validates the *declared* gates.
It never edits workflows, never runs CI, never deploys, and never
invents a result: without a declaration the verdict is
"insufficient data". Stdlib only, provider-neutral, cost 0.0.
"""
from .platform import CicdGatesPlatform

__all__ = ["CicdGatesPlatform"]
