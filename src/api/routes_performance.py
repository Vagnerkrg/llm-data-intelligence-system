"""Performance API routes (V1.32 #151).

Read endpoints accept the read-only key; every endpoint that
changes state (running a scenario, promoting a baseline,
suppressing/acknowledging an alert, evaluating an optimization)
requires the ``execute`` scope. All endpoints are rate-limited,
like the rest of the V1 API, and every error uses the canonical
``{"error": ...}`` envelope (V1.30 #173).

The API runs scenarios *synchronously* against the in-process
``noop`` target only — it never fetches an arbitrary URL (an API
that fetches URLs is an SSRF hole) and it is meant for short
runs: the ``gate`` preset or a scenario with ``max_iterations``.
Long runs belong to ``scripts/run_load_test.py``.
"""

from __future__ import annotations

from dataclasses import replace

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_performance_platform
from src.api.exceptions import NotFoundAPIException, ValidationAPIException
from src.api.rate_limit import check_rate_limit
from src.performance.alerts import default_rules
from src.performance.correlation import CapacityInput
from src.performance.harness import noop_target
from src.performance.platform import PerformancePlatform
from src.performance.reports import REPORT_NAMES
from src.performance.scenarios import SCENARIO_KINDS, preset, preset_names

router = APIRouter()


class RunScenarioRequest(BaseModel):
    """Run a scenario (preset name, with optional overrides)."""

    scenario: str = Field(default="gate", description="Built-in preset name")
    virtual_users: int | None = Field(default=None, ge=1)
    duration_seconds: int | None = Field(default=None, ge=1)
    max_iterations: int | None = Field(default=None, ge=1)
    target: str = Field(
        default="noop",
        description="Only 'noop' is exposed by the API",
    )
    notes: str = ""


class EvaluateOptimizationRequest(BaseModel):
    """Evaluate an optimization between two recorded runs."""

    before_run_id: str = Field(..., min_length=1)
    after_run_id: str = Field(..., min_length=1)
    cost_before: float | None = None
    cost_after: float | None = None
    quality_before: float | None = None
    quality_after: float | None = None


class CorrelateRequest(BaseModel):
    """Correlate one run with a declared capacity."""

    max_rps: float = Field(..., gt=0)
    max_concurrent: int = Field(..., ge=1)
    cpu_cores: int = Field(..., ge=1)
    memory_gb: float = Field(..., gt=0)
    cost_per_request: float = Field(default=0.0, ge=0.0)


def _platform(
    platform: PerformancePlatform = Depends(get_performance_platform),
) -> PerformancePlatform:
    return platform


@router.get(
    "/api/v1/performance/health",
    dependencies=[Depends(verify_api_key), Depends(check_rate_limit)],
    status_code=status.HTTP_200_OK,
    summary="Performance platform health",
    tags=["performance"],
)
def performance_health(platform: PerformancePlatform = Depends(_platform)):
    """Run/baseline/alert counts and the data directory."""
    return platform.health()


@router.get(
    "/api/v1/performance/scenarios",
    dependencies=[Depends(verify_api_key), Depends(check_rate_limit)],
    status_code=status.HTTP_200_OK,
    summary="Load-test scenarios",
    tags=["performance"],
)
def list_scenarios():
    """Built-in presets and scenario kinds."""
    return {
        "presets": [preset(name).to_dict() for name in preset_names()],
        "kinds": list(SCENARIO_KINDS),
        "report_names": list(REPORT_NAMES),
    }


@router.get(
    "/api/v1/performance/dashboard",
    dependencies=[Depends(verify_api_key), Depends(check_rate_limit)],
    status_code=status.HTTP_200_OK,
    summary="Performance dashboard",
    tags=["performance"],
)
def performance_dashboard(platform: PerformancePlatform = Depends(_platform)):
    """P50/P75/P95/P99, throughput, errors, resources, bottlenecks."""
    return platform.dashboard()


@router.get(
    "/api/v1/performance/runs",
    dependencies=[Depends(verify_api_key), Depends(check_rate_limit)],
    status_code=status.HTTP_200_OK,
    summary="List load runs",
    tags=["performance"],
)
def list_runs(platform: PerformancePlatform = Depends(_platform)):
    """Recorded runs, oldest first (summaries, no samples)."""
    return {"runs": [run.to_dict() for run in platform.runs()]}


@router.get(
    "/api/v1/performance/runs/{run_id}",
    dependencies=[Depends(verify_api_key), Depends(check_rate_limit)],
    status_code=status.HTTP_200_OK,
    summary="One load run",
    tags=["performance"],
)
def get_run(run_id: str, platform: PerformancePlatform = Depends(_platform)):
    """Full run: metrics, gate verdict, baseline comparison, bottlenecks."""
    run = platform.get_run(run_id)
    if run is None:
        raise NotFoundAPIException(f"unknown run {run_id!r}")
    gate = platform.gate_result(run_id)
    comparison = platform.comparison(run_id)
    return {
        "run": run.to_dict(),
        "gate": gate.to_dict() if gate is not None else None,
        "baseline_comparison": (
            comparison.to_dict() if comparison is not None else None
        ),
        "bottlenecks": platform.bottlenecks(run_id),
    }


@router.get(
    "/api/v1/performance/reports/{name}",
    dependencies=[Depends(verify_api_key), Depends(check_rate_limit)],
    status_code=status.HTTP_200_OK,
    summary="Performance report",
    tags=["performance"],
)
def get_report(name: str, platform: PerformancePlatform = Depends(_platform)):
    """One of the seven reports (daily/weekly/monthly/load-test/
    stress-test/performance-regression/optimization)."""
    if name not in REPORT_NAMES:
        raise ValidationAPIException(
            f"unknown report {name!r}; expected one of {REPORT_NAMES}"
        )
    return platform.report(name)


@router.get(
    "/api/v1/performance/alerts",
    dependencies=[Depends(verify_api_key), Depends(check_rate_limit)],
    status_code=status.HTTP_200_OK,
    summary="Performance alerts",
    tags=["performance"],
)
def list_alerts(platform: PerformancePlatform = Depends(_platform)):
    """Alert rules and fired alerts (most recent first)."""
    return {
        "rules": [rule.to_dict() for rule in default_rules()],
        "fired": [alert.to_dict() for alert in platform.alerts()],
        "active": [alert.to_dict() for alert in platform.active_alerts()],
    }


@router.get(
    "/api/v1/performance/baselines",
    dependencies=[Depends(verify_api_key), Depends(check_rate_limit)],
    status_code=status.HTTP_200_OK,
    summary="Performance baselines",
    tags=["performance"],
)
def list_baselines(platform: PerformancePlatform = Depends(_platform)):
    """Stored baselines, one per scenario."""
    return {"baselines": [item.to_dict() for item in platform.baselines()]}


@router.post(
    "/api/v1/performance/runs",
    dependencies=[Depends(require_execute_scope), Depends(check_rate_limit)],
    status_code=status.HTTP_202_ACCEPTED,
    summary="Run a load scenario",
    tags=["performance"],
)
def run_scenario(
    request: RunScenarioRequest,
    platform: PerformancePlatform = Depends(_platform),
):
    """Run a preset scenario against the in-process ``noop`` target.

    Synchronous and meant for short runs (the ``gate`` preset or
    ``max_iterations``). Long runs belong to
    ``scripts/run_load_test.py``.
    """
    if request.target != "noop":
        raise ValidationAPIException(
            "only the 'noop' target is exposed by the API; "
            "use scripts/run_load_test.py for HTTP targets"
        )
    try:
        scenario = preset(request.scenario)
    except KeyError as exc:
        raise ValidationAPIException(
            f"unknown scenario preset {request.scenario!r}; "
            f"expected one of {preset_names()}"
        ) from exc
    if request.virtual_users is not None:
        scenario = replace(scenario, virtual_users=request.virtual_users)
    if request.duration_seconds is not None:
        scenario = replace(
            scenario,
            duration_seconds=request.duration_seconds,
            ramp_up_seconds=min(scenario.ramp_up_seconds, request.duration_seconds),
        )
    if request.max_iterations is not None:
        scenario = replace(scenario, max_iterations=request.max_iterations)
    try:
        run = platform.run_scenario(
            scenario,
            noop_target,
            target_name="noop",
            notes=request.notes,
        )
    except ValueError as exc:
        raise ValidationAPIException(str(exc)) from exc
    gate = platform.gate_result(run.run_id)
    return {
        "run_id": run.run_id,
        "scenario": scenario.to_dict(),
        "metrics": run.metrics.to_dict(),
        "gate_verdict": gate.verdict if gate is not None else None,
    }


@router.post(
    "/api/v1/performance/baselines/{scenario_name}",
    dependencies=[Depends(require_execute_scope), Depends(check_rate_limit)],
    status_code=status.HTTP_200_OK,
    summary="Promote a baseline",
    tags=["performance"],
)
def promote_baseline(
    scenario_name: str, platform: PerformancePlatform = Depends(_platform)
):
    """Promote the latest run of ``scenario_name`` to baseline."""
    baseline = platform.promote_baseline(scenario_name)
    if baseline is None:
        raise NotFoundAPIException(f"no recorded run for scenario {scenario_name!r}")
    return {"baseline": baseline.to_dict()}


@router.post(
    "/api/v1/performance/alerts/{key}/suppress",
    dependencies=[Depends(require_execute_scope), Depends(check_rate_limit)],
    status_code=status.HTTP_200_OK,
    summary="Suppress an alert rule",
    tags=["performance"],
)
def suppress_alert_rule(key: str, platform: PerformancePlatform = Depends(_platform)):
    """Suppress alert rule ``key`` (unknown keys return 404)."""
    if not platform.suppress_alert_rule(key):
        raise NotFoundAPIException(f"unknown alert rule {key!r}")
    return {"key": key, "suppressed": True}


@router.post(
    "/api/v1/performance/alerts/{fingerprint}/acknowledge",
    dependencies=[Depends(require_execute_scope), Depends(check_rate_limit)],
    status_code=status.HTTP_200_OK,
    summary="Acknowledge a fired alert",
    tags=["performance"],
)
def acknowledge_alert(
    fingerprint: str, platform: PerformancePlatform = Depends(_platform)
):
    """Acknowledge the fired alert ``fingerprint`` (unknown: 404)."""
    if not platform.acknowledge_alert(fingerprint):
        raise NotFoundAPIException(f"unknown alert fingerprint {fingerprint!r}")
    return {"fingerprint": fingerprint, "acknowledged": True}


@router.post(
    "/api/v1/performance/optimizations/evaluate",
    dependencies=[Depends(require_execute_scope), Depends(check_rate_limit)],
    status_code=status.HTTP_200_OK,
    summary="Evaluate an optimization",
    tags=["performance"],
)
def evaluate_optimization_endpoint(
    request: EvaluateOptimizationRequest,
    platform: PerformancePlatform = Depends(_platform),
):
    """Decide Improve/Neutral/Regress/Reject between two runs."""
    evaluation = platform.evaluate_optimization(
        request.before_run_id,
        request.after_run_id,
        cost_before=request.cost_before,
        cost_after=request.cost_after,
        quality_before=request.quality_before,
        quality_after=request.quality_after,
    )
    if evaluation is None:
        raise NotFoundAPIException("unknown run id in before_run_id/after_run_id")
    return {"evaluation": evaluation.to_dict()}


@router.post(
    "/api/v1/performance/runs/{run_id}/correlate",
    dependencies=[Depends(verify_api_key), Depends(check_rate_limit)],
    status_code=status.HTTP_200_OK,
    summary="Correlate a run with declared capacity",
    tags=["performance"],
)
def correlate_run(
    run_id: str,
    request: CorrelateRequest,
    platform: PerformancePlatform = Depends(_platform),
):
    """Load + declared capacity + latency + cost + error rate."""
    correlation = platform.correlate(
        run_id,
        CapacityInput(
            max_rps=request.max_rps,
            max_concurrent=request.max_concurrent,
            cpu_cores=request.cpu_cores,
            memory_gb=request.memory_gb,
        ),
        cost_per_request=request.cost_per_request,
    )
    if correlation is None:
        raise NotFoundAPIException(f"unknown run {run_id!r}")
    return {"correlation": correlation.to_dict()}
