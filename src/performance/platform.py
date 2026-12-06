"""Performance platform facade (V1.32 #151).

One object holds the platform state: the recorded runs, the
baselines, the gate verdicts, the alert manager and the
optimization evaluations. The API reads from this facade; tests
construct it directly. It is deliberately in-memory for runs
(the JSONL store persists them when a data directory is given)
and never invents data it does not have: every report says how
many runs it is based on, and a dashboard with no runs says so.

Known boundaries (documented in the ADR):

- executions triggered through ``POST /api/v1/ask`` do not record
  into this facade yet — wiring the execution path into the
  platform is follow-up work (the same boundary #159 documents
  for its facade);
- capacity inputs are declared, not measured — #150 (capacity
  planning) owns measured capacity;
- the cost model is 0.0 on local infrastructure (the #158/#159
  convention), so cost never drives a decision here.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from src.performance.alerts import Alert, AlertManager, default_rules
from src.performance.baselines import (
    Baseline,
    BaselineComparison,
    BaselineStore,
    compare_to_baseline,
)
from src.performance.bottlenecks import detect_bottlenecks
from src.performance.config import PerformanceConfig, load_performance_config
from src.performance.correlation import CapacityInput, Correlation, correlate
from src.performance.dashboard import build_dashboard
from src.performance.gates import GateResult, evaluate_gate
from src.performance.harness import LoadRun, LoadRunner, TargetCallable
from src.performance.optimization import OptimizationEvaluation, evaluate_optimization
from src.performance.reports import REPORT_NAMES, generate_report
from src.performance.scenarios import Scenario
from src.performance.store import RunStore

AUDIT_RUN_STARTED = "llm.performance_run_started"
AUDIT_RUN_FINISHED = "llm.performance_run_finished"
AUDIT_GATE_EVALUATED = "llm.performance_gate_evaluated"
AUDIT_ALERT_FIRED = "llm.performance_alert_fired"
AUDIT_BASELINE_PROMOTED = "llm.performance_baseline_promoted"


class PerformancePlatform:
    """In-memory facade over the performance engineering services."""

    def __init__(
        self,
        config: PerformanceConfig | None = None,
        *,
        persist: bool = False,
    ) -> None:
        self.config = config or load_performance_config()
        self._runner = LoadRunner()
        self._runs: list[LoadRun] = []
        self._gate_verdicts: dict[str, GateResult] = {}
        self._comparisons: dict[str, BaselineComparison] = {}
        self._alert_manager = AlertManager(default_rules())
        self._optimizations: list[OptimizationEvaluation] = []
        self._audit_events: list[dict[str, object]] = []
        self._baselines = BaselineStore(self.config.data_dir)
        self._store = RunStore(self.config.data_dir) if persist else None
        if self._store is not None:
            for run in self._store.load_all(retention_days=self.config.retention_days):
                self._runs.append(run)

    # -- audit -----------------------------------------------------------
    def _audit(self, event: str, run_id: str, detail: str) -> None:
        self._audit_events.append(
            {
                "event": event,
                "run_id": run_id,
                "detail": detail,
                "at": datetime.now(timezone.utc).isoformat(),
            }
        )

    def audit_log(self) -> list[dict[str, object]]:
        """Audit events, oldest first (a copy)."""
        return list(self._audit_events)

    # -- runs ------------------------------------------------------------
    def run_scenario(
        self,
        scenario: Scenario,
        target: TargetCallable,
        *,
        target_name: str = "callable",
        notes: str = "",
        evaluate: bool = True,
    ) -> LoadRun:
        """Run ``scenario`` against ``target`` and record the run.

        Validates the scenario against the configuration caps
        first (a run that would exceed a cap raises ``ValueError``).
        When ``evaluate`` is true, the gate is evaluated, the run
        is compared to its baseline, and the alerts are evaluated —
        all recorded on the platform.
        """
        violations = scenario.validate(
            max_virtual_users=self.config.max_virtual_users,
            max_duration_seconds=self.config.max_duration_seconds,
        )
        if violations:
            raise ValueError("invalid scenario: " + "; ".join(violations))
        self._audit(AUDIT_RUN_STARTED, "", scenario.name)
        run = self._runner.run(scenario, target, target_name=target_name, notes=notes)
        self._record_run(run, evaluate=evaluate)
        return run

    def _record_run(self, run: LoadRun, *, evaluate: bool) -> None:
        self._runs.append(run)
        if self._store is not None:
            self._store.append(run)
        self._audit(
            AUDIT_RUN_FINISHED,
            run.run_id,
            f"{run.scenario.name}: {run.metrics.requests} requests, "
            f"p95 {run.metrics.latency.p95_ms:.1f} ms, "
            f"error rate {run.metrics.error_rate * 100:.2f}%",
        )
        if not evaluate:
            return
        gate = evaluate_gate(run, self.config)
        self._gate_verdicts[run.run_id] = gate
        self._audit(AUDIT_GATE_EVALUATED, run.run_id, f"gate verdict {gate.verdict}")
        baseline = self._baselines.load(run.scenario.name)
        if baseline is not None:
            comparison = compare_to_baseline(
                run,
                baseline,
                regression_latency_pct=self.config.regression_latency_pct,
                regression_error_delta=self.config.regression_error_delta,
            )
            self._comparisons[run.run_id] = comparison
        fired = self._alert_manager.evaluate(
            run,
            self.config,
            baseline_p95_ms=(baseline.p95_ms if baseline is not None else None),
            baseline_error_rate=(baseline.error_rate if baseline is not None else None),
        )
        for alert in fired:
            self._audit(AUDIT_ALERT_FIRED, run.run_id, alert.message)

    def record_external_run(self, run: LoadRun) -> None:
        """Record a run produced outside the platform (e.g. the CLI)."""
        self._record_run(run, evaluate=True)

    def runs(self) -> list[LoadRun]:
        """Recorded runs, oldest first (a copy)."""
        return list(self._runs)

    def get_run(self, run_id: str) -> LoadRun | None:
        """One run by id (``None`` when unknown)."""
        for run in self._runs:
            if run.run_id == run_id:
                return run
        return None

    # -- gates, baselines, alerts ---------------------------------------
    def gate_result(self, run_id: str) -> GateResult | None:
        """Gate evaluation of ``run_id`` (``None`` when not evaluated)."""
        return self._gate_verdicts.get(run_id)

    def gate_verdicts(self) -> dict[str, str]:
        """Run id -> gate verdict, for reports."""
        return {
            run_id: result.verdict for run_id, result in self._gate_verdicts.items()
        }

    def comparison(self, run_id: str) -> BaselineComparison | None:
        """Baseline comparison of ``run_id`` (``None`` when no baseline)."""
        return self._comparisons.get(run_id)

    def regression_run_ids(self) -> list[str]:
        """Runs flagged as regressions against their baseline."""
        return [
            run_id
            for run_id, comparison in self._comparisons.items()
            if comparison.is_regression
        ]

    def promote_baseline(self, scenario_name: str) -> Baseline | None:
        """Promote the latest run of ``scenario_name`` to baseline.

        Returns ``None`` when the scenario has no recorded run.
        """
        candidates = [run for run in self._runs if run.scenario.name == scenario_name]
        if not candidates:
            return None
        baseline = Baseline.from_run(candidates[-1])
        self._baselines.save(baseline)
        self._audit(
            AUDIT_BASELINE_PROMOTED,
            baseline.run_id,
            f"baseline for {scenario_name} promoted from {baseline.run_id}",
        )
        return baseline

    def baselines(self) -> list[Baseline]:
        """All stored baselines."""
        return self._baselines.list()

    def alerts(self) -> list[Alert]:
        """Fired alerts, most recent first."""
        return self._alert_manager.fired_alerts()

    def active_alerts(self) -> list[Alert]:
        """Fired alerts that are neither acknowledged nor suppressed."""
        return self._alert_manager.active_alerts()

    def suppress_alert_rule(self, key: str) -> bool:
        """Suppress alert rule ``key`` (``False`` when unknown)."""
        return self._alert_manager.suppress(key)

    def acknowledge_alert(self, fingerprint: str) -> bool:
        """Acknowledge a fired alert (``False`` when unknown)."""
        return self._alert_manager.acknowledge(fingerprint)

    # -- dashboard, reports, correlation, optimization ------------------
    def dashboard(self) -> dict[str, object]:
        """Dashboard payload over the recorded runs."""
        return build_dashboard(
            self._runs,
            regression_run_ids=self.regression_run_ids(),
            max_cpu_percent=self.config.max_cpu_percent,
            max_memory_percent=self.config.max_memory_percent,
        )

    def bottlenecks(self, run_id: str) -> list[dict[str, object]]:
        """Bottlenecks of one run (empty list when the run is unknown)."""
        run = self.get_run(run_id)
        if run is None:
            return []
        return [
            item.to_dict()
            for item in detect_bottlenecks(
                run,
                max_cpu_percent=self.config.max_cpu_percent,
                max_memory_percent=self.config.max_memory_percent,
            )
        ]

    def report(self, name: str) -> dict[str, object]:
        """Report ``name`` over the recorded runs."""
        return generate_report(
            name,
            self._runs,
            gate_verdicts=self.gate_verdicts(),
            regression_run_ids=self.regression_run_ids(),
            optimizations=[item.to_dict() for item in self._optimizations],
        )

    def correlate(
        self,
        run_id: str,
        capacity: CapacityInput,
        *,
        cost_per_request: float = 0.0,
    ) -> Correlation | None:
        """Correlate one run with a declared capacity (``None`` if unknown)."""
        run = self.get_run(run_id)
        if run is None:
            return None
        others = [
            other
            for other in self._runs
            if other.scenario.name == run.scenario.name and other.run_id != run_id
        ]
        return correlate(
            run,
            capacity,
            cost_per_request=cost_per_request,
            other_runs_same_scenario=others,
        )

    def evaluate_optimization(
        self,
        before_run_id: str,
        after_run_id: str,
        *,
        cost_before: float | None = None,
        cost_after: float | None = None,
        quality_before: float | None = None,
        quality_after: float | None = None,
    ) -> OptimizationEvaluation | None:
        """Evaluate an optimization between two runs (``None`` if unknown)."""
        before = self.get_run(before_run_id)
        after = self.get_run(after_run_id)
        if before is None or after is None:
            return None
        evaluation = evaluate_optimization(
            before,
            after,
            max_error_rate=self.config.max_error_rate,
            cost_before=cost_before,
            cost_after=cost_after,
            quality_before=quality_before,
            quality_after=quality_after,
        )
        self._optimizations.append(evaluation)
        return evaluation

    def optimizations(self) -> list[OptimizationEvaluation]:
        """Recorded optimization evaluations."""
        return list(self._optimizations)

    # -- health, export/import ------------------------------------------
    def health(self) -> dict[str, object]:
        """Platform health: counts, last run, storage."""
        last = self._runs[-1] if self._runs else None
        return {
            "status": "healthy",
            "runs_recorded": len(self._runs),
            "baselines": len(self._baselines.list()),
            "alerts_fired": len(self._alert_manager.fired_alerts()),
            "alerts_active": len(self.active_alerts()),
            "gate_failures": sum(
                1 for result in self._gate_verdicts.values() if result.verdict == "FAIL"
            ),
            "last_run_id": last.run_id if last is not None else None,
            "data_dir": self.config.data_dir,
            "report_names": list(REPORT_NAMES),
        }

    def export_runs(self) -> str:
        """All recorded runs as one JSONL document."""
        return "".join(
            json.dumps(run.to_full_dict(), sort_keys=True) + "\n" for run in self._runs
        )

    def import_runs(self, document: str) -> tuple[int, int]:
        """Import runs from a JSONL document; returns ``(imported, skipped)``."""
        existing = {run.run_id for run in self._runs}
        imported = 0
        skipped = 0
        for line in document.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                run = LoadRun.from_full_dict(json.loads(line))
            except (ValueError, KeyError, TypeError):
                skipped += 1
                continue
            if run.run_id in existing:
                skipped += 1
                continue
            self._runs.append(run)
            existing.add(run.run_id)
            imported += 1
        return imported, skipped
