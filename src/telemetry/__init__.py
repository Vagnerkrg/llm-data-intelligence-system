"""Cloud-native observability & telemetry policy (issue #135).

Declared policy model only: signal catalog, pipeline stages,
cardinality budgets, sampling, retention and correlation rules.
It complements #159 (runtime observability: SLOs, /metrics,
dashboards) by governing *how* telemetry is produced and moved,
not by re-implementing collection. Stdlib only, provider-neutral,
local cost 0.0, nothing is exported anywhere.
"""
from .config import TelemetryConfig
from .platform import TelemetryPlatform

__all__ = ["TelemetryConfig", "TelemetryPlatform"]
