"""FinOps layer (V1.32 #162): provider-neutral, local-first.

Costs are only ever computed from operator-declared amounts.
Nothing here calls a cloud or billing API, and no price is ever
invented: without a declared amount the answer is
"insufficient data".
"""
from src.finops.config import FinOpsConfig
from src.finops.platform import FinOpsPlatform

__all__ = ["FinOpsConfig", "FinOpsPlatform"]
