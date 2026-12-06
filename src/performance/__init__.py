"""Performance engineering package (V1.32 #151)."""

from src.performance.alerts import Alert, AlertManager, AlertRule
from src.performance.baselines import Baseline, BaselineStore
from src.performance.bottlenecks import Bottleneck, detect_bottlenecks
from src.performance.config import (
    PerformanceConfig,
    load_performance_config,
    validate_performance_config,
)
from src.performance.correlation import CapacityInput, Correlation, correlate
from src.performance.dashboard import build_dashboard
from src.performance.gates import GateResult, evaluate_gate
from src.performance.harness import (
    LoadRun,
    LoadRunner,
    TargetResult,
    http_target,
    noop_target,
)
from src.performance.metrics import (
    LatencyStats,
    ResourceSnapshot,
    RunMetrics,
    Sample,
    compute_run_metrics,
    latency_stats,
    percentile,
)
from src.performance.optimization import OptimizationEvaluation, evaluate_optimization
from src.performance.platform import PerformancePlatform
from src.performance.profiling import StageProfiler
from src.performance.reports import REPORT_NAMES, generate_report
from src.performance.scenarios import Scenario, preset, preset_names
from src.performance.store import RunStore

__all__ = [
    "Alert",
    "AlertManager",
    "AlertRule",
    "Baseline",
    "BaselineStore",
    "Bottleneck",
    "CapacityInput",
    "Correlation",
    "GateResult",
    "LatencyStats",
    "LoadRun",
    "LoadRunner",
    "OptimizationEvaluation",
    "PerformanceConfig",
    "PerformancePlatform",
    "ResourceSnapshot",
    "RunMetrics",
    "RunStore",
    "Sample",
    "Scenario",
    "StageProfiler",
    "TargetResult",
    "build_dashboard",
    "correlate",
    "detect_bottlenecks",
    "evaluate_gate",
    "evaluate_optimization",
    "generate_report",
    "http_target",
    "latency_stats",
    "load_performance_config",
    "noop_target",
    "percentile",
    "preset",
    "preset_names",
    "REPORT_NAMES",
    "compute_run_metrics",
    "validate_performance_config",
]
