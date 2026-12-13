"""Cloud autoscaling & resource management (V1.32 #160).

Recommendation-only, provider-neutral, stdlib-only. See
docs/autoscaling/ and ADR-019-008.
"""
from .config import AutoscalingConfig, load_autoscaling_config
from .metrics import AutoscalingSample
from .platform import AutoscalingPlatform

__all__ = ["AutoscalingConfig", "AutoscalingPlatform",
           "AutoscalingSample", "load_autoscaling_config"]
