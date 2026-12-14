"""Testes isolados de Production Health (issue #127)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.production_health.config import COMPONENTS, ProductionHealthConfig
from src.production_health.platform import ProductionHealthPlatform
from src.production_health.store import ProductionHealthStore

NOW = "2026-12-06T12:00:00+00:00"
FRESH = "2026-12-06T11:59:00+00:00"
STALE = "2026-12-06T10:00:00+00:00"

def platform():
    return ProductionHealthPlatform(
        ProductionHealthConfig(store_path=""),
        store=ProductionHealthStore(None))

def observe_all(p, status="pass", when=FRESH, skip=()):
    for component in COMPONENTS:
        if component in skip:
            continue
        p.record_observation({"component": component, "check_type": "readiness",
                              "status": status, "observed_at": when,
                              "declared_by": "ops"})

class ProductionHealthTests(unittest.TestCase):
    def test_empty_is_insufficient_data(self):
        p = platform()
        self.assertEqual(p.health(NOW)["status"], "insufficient data")
        self.assertFalse(p.readiness(NOW)["ready"])
        self.assertEqual(p.metrics()["status"], "insufficient data")
        self.assertEqual(p.alerts(NOW)["status"], "insufficient data")

    def test_all_healthy_is_ready(self):
        p = platform(); observe_all(p)
        self.assertEqual(p.health(NOW)["status"], "healthy")
        self.assertTrue(p.readiness(NOW)["ready"])

    def test_stale_observation_is_unknown(self):
        p = platform(); observe_all(p, when=STALE)
        self.assertEqual(p.health(NOW)["status"], "insufficient data")
        self.assertFalse(p.readiness(NOW)["ready"])

    def test_missing_component_blocks_readiness(self):
        p = platform(); observe_all(p, skip=("storage",))
        self.assertFalse(p.readiness(NOW)["ready"])
        self.assertIn("storage: unknown", p.readiness(NOW)["blockers"])

    def test_failed_readiness_is_unavailable(self):
        p = platform(); observe_all(p)
        p.record_observation({"component": "database", "check_type": "readiness",
                              "status": "fail", "observed_at": FRESH,
                              "declared_by": "ops"})
        self.assertEqual(p.health(NOW)["status"], "unavailable")
        findings = p.alerts(NOW)["findings"]
        self.assertTrue(any(f["severity"] == "critical" for f in findings))
        self.assertEqual(p.alerts(NOW)["notifications_sent"], 0)

    def test_degraded_blocks_readiness(self):
        p = platform(); observe_all(p)
        p.record_observation({"component": "api", "check_type": "dependency",
                              "status": "degraded", "observed_at": FRESH,
                              "declared_by": "ops"})
        self.assertEqual(p.health(NOW)["status"], "degraded")
        self.assertFalse(p.readiness(NOW)["ready"])

    def test_liveness_failure_marks_unavailable(self):
        p = platform(); observe_all(p)
        p.record_observation({"component": "agent_runtime", "check_type": "liveness",
                              "status": "fail", "observed_at": FRESH,
                              "declared_by": "ops"})
        states = {c["component"]: c["state"] for c in p.health(NOW)["components"]}
        self.assertEqual(states["agent_runtime"], "unavailable")

    def test_check_definition_validation(self):
        p = platform()
        ok = p.register_check({"component": "api", "check_type": "readiness",
                               "name": "api-ready", "owner": "ops",
                               "declared_by": "ops", "timeout_ms": 500,
                               "runbook_link": "docs/production-health/runbook.md"})
        self.assertTrue(ok["critical"])
        with self.assertRaises(ValueError):
            p.register_check({"component": "api", "check_type": "readiness",
                              "name": "slow", "owner": "ops", "declared_by": "ops",
                              "timeout_ms": 99999})
        with self.assertRaises(ValueError):
            p.register_check({"component": "nope", "check_type": "readiness",
                              "name": "x", "owner": "ops", "declared_by": "ops"})

    def test_secret_fields_rejected(self):
        p = platform()
        with self.assertRaises(ValueError):
            p.record_observation({"component": "api", "check_type": "readiness",
                                  "status": "pass", "observed_at": FRESH,
                                  "declared_by": "ops", "api_key": "x"})

    def test_metrics_aggregation_declared_only(self):
        p = platform()
        p.record_metrics({"observed_at": FRESH, "declared_by": "ops",
                          "requests": 100, "errors": 5, "latency_p95_ms": 300,
                          "cpu_percent": 40})
        p.record_metrics({"observed_at": FRESH, "declared_by": "ops",
                          "requests": 100, "errors": 5, "latency_p95_ms": 500})
        m = p.metrics()["metrics"]
        self.assertEqual(m["requests"], 200)
        self.assertEqual(m["error_rate"], 0.05)
        self.assertEqual(m["success_rate"], 0.95)
        self.assertEqual(m["max_declared_latency_p95_ms"], 500)

    def test_metrics_validation(self):
        p = platform()
        with self.assertRaises(ValueError):
            p.record_metrics({"observed_at": FRESH, "declared_by": "ops",
                              "requests": 10, "errors": 11})
        with self.assertRaises(ValueError):
            p.record_metrics({"observed_at": FRESH, "declared_by": "ops"})

    def test_threshold_breach_and_runbook_finding(self):
        p = platform()
        p.record_metrics({"observed_at": FRESH, "declared_by": "ops",
                          "requests": 100, "errors": 20})
        p.declare_threshold({"metric": "error_rate", "warning": 0.05,
                             "critical": 0.10, "owner": "ops",
                             "declared_by": "ops"})
        findings = p.alerts(NOW)["findings"]
        self.assertTrue(any(f["severity"] == "critical" and f["metric"] == "error_rate"
                            for f in findings))
        self.assertTrue(any("runbook" in f.get("finding", "") for f in findings))

    def test_threshold_order_validation(self):
        p = platform()
        with self.assertRaises(ValueError):
            p.declare_threshold({"metric": "error_rate", "warning": 0.2,
                                 "critical": 0.1, "owner": "ops",
                                 "declared_by": "ops"})

    def test_verification_requires_evidence_for_result(self):
        p = platform()
        p.record_verification({"kind": "smoke", "steps": ["call /health"],
                               "expected": "200", "declared_by": "ops"})
        with self.assertRaises(ValueError):
            p.record_verification({"kind": "recovery", "steps": ["restore"],
                                   "expected": "ready", "declared_by": "ops",
                                   "result": "pass"})
        ok = p.record_verification({"kind": "recovery", "steps": ["restore"],
                                    "expected": "ready", "declared_by": "ops",
                                    "result": "pass", "evidence": "drill-1",
                                    "verified_by": "ops2", "verified_at": FRESH})
        self.assertEqual(ok["result"], "pass")

    def test_classify_incident(self):
        p = platform()
        self.assertEqual(p.classify_incident({})["severity"], "insufficient data")
        self.assertEqual(p.classify_incident({"data_loss": True})["severity"], "SEV-1")
        self.assertEqual(p.classify_incident(
            {"critical_component_unavailable": True})["severity"], "SEV-2")
        self.assertEqual(p.classify_incident({"degraded": True})["severity"], "SEV-3")
        self.assertEqual(p.classify_incident(
            {"users_affected_percent": 1})["severity"], "SEV-4")

    def test_dashboard_cost_zero(self):
        p = platform(); observe_all(p)
        d = p.dashboard(NOW)
        self.assertEqual(d["cost_usd"], 0.0)
        self.assertEqual(d["status"], "healthy")

if __name__ == "__main__":
    unittest.main()
