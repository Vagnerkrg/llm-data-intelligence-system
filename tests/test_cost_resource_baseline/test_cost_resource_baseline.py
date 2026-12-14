import sys, tempfile, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.cost_resource_baseline import CostResourceBaselinePlatform
from src.cost_resource_baseline.config import (CostResourceBaselineConfig,
                                              RETENTION_CLASSES)
from src.cost_resource_baseline.reports import build_report
from src.cost_resource_baseline.store import CostResourceBaselineStore

NOW = datetime(2026, 12, 6, tzinfo=timezone.utc)

def platform(store=None):
    return CostResourceBaselinePlatform(
        config=CostResourceBaselineConfig(store_path=""),
        store=store or CostResourceBaselineStore(None), now=lambda: NOW)

def policy(p, env="production", **over):
    payload = {"environment": env, "owner": "ops", "declared_by": "vagner",
               "allocations": {"compute": {"request": 1, "limit": 4,
                                           "unit": "vcpu"}},
               "retention_days": {c: 30 for c in RETENTION_CLASSES},
               "scaling": {"min_replicas": 1, "max_replicas": 3},
               "cleanup_policy": "review weekly",
               "shutdown_policy": "off hours" if env == "development" else None,
               "runaway_protection": "alert and cap"}
    payload.update(over)
    return p.declare_policy(payload)

def resource(p, rid="api-prod", env="production", **over):
    payload = {"resource_id": rid, "environment": env, "service": "api",
               "owner": "ops", "kind": "compute", "criticality": "critical",
               "cost_class": "medium",
               "allocation": {"request": 1, "limit": 2, "unit": "vcpu"},
               "tags": {"environment": env, "service": "api", "owner": "ops"},
               "replicas": 2, "declared_by": "vagner"}
    payload.update(over)
    return p.register_resource(payload)

def usage(p, rid="api-prod", used=1.0, hours_ago=1, **over):
    payload = {"resource_id": rid,
               "observed_at": (NOW - timedelta(hours=hours_ago)).isoformat(),
               "used": used, "unit": "vcpu", "declared_by": "vagner"}
    payload.update(over)
    return p.record_usage(payload)

def ready_platform():
    p = platform(); policy(p); resource(p); usage(p)
    return p

class TestBaseline(unittest.TestCase):
    def test_empty_is_insufficient_data(self):
        ev = platform().evaluate()
        self.assertEqual(ev["status"], "insufficient data")
        self.assertFalse(ev["baseline_ready"])

    def test_ready_baseline(self):
        ev = ready_platform().evaluate()
        self.assertTrue(ev["baseline_ready"], ev["blockers"])
        self.assertEqual(ev["resources"][0]["utilization"], 0.5)

    def test_owner_and_tags_required(self):
        p = platform()
        with self.assertRaises(ValueError):
            resource(p, tags={"environment": "production", "service": "api"})
        with self.assertRaises(ValueError):
            resource(p, tags={"environment": "staging", "service": "api",
                              "owner": "ops"})

    def test_secret_fields_rejected(self):
        p = platform()
        with self.assertRaises(ValueError):
            policy(p, api_key="x")
        with self.assertRaises(ValueError):
            resource(p, owner="sk-abc")

    def test_request_above_limit_rejected(self):
        with self.assertRaises(ValueError):
            resource(platform(), allocation={"request": 3, "limit": 2,
                                             "unit": "vcpu"})

    def test_missing_retention_blocks(self):
        p = platform(); policy(p, retention_days={"log": 7})
        resource(p); usage(p)
        ev = p.evaluate()
        self.assertFalse(ev["baseline_ready"])
        self.assertTrue(any("retention not declared" in b
                            for b in ev["blockers"]))

    def test_resource_above_environment_allocation_blocks(self):
        p = platform(); policy(p)
        resource(p, allocation={"request": 1, "limit": 9, "unit": "vcpu"})
        usage(p)
        self.assertTrue(any("exceeds environment" in b
                            for b in p.evaluate()["blockers"]))

    def test_no_usage_sample_blocks(self):
        p = platform(); policy(p); resource(p)
        self.assertTrue(any("no declared usage" in b
                            for b in p.evaluate()["blockers"]))

    def test_stale_usage_blocks(self):
        p = platform(); policy(p); resource(p); usage(p, hours_ago=72)
        self.assertTrue(any("stale" in b for b in p.evaluate()["blockers"]))

    def test_exhaustion_blocks(self):
        p = platform(); policy(p); resource(p); usage(p, used=2.5)
        self.assertTrue(any("exhaustion" in b
                            for b in p.evaluate()["blockers"]))

    def test_warning_utilization_warns_not_blocks(self):
        p = platform(); policy(p); resource(p); usage(p, used=1.7)
        ev = p.evaluate()
        self.assertTrue(ev["baseline_ready"], ev["blockers"])
        self.assertTrue(any("warning utilization" in w for w in ev["warnings"]))

    def test_anomaly_warning_from_declared_samples(self):
        p = platform(); policy(p); resource(p)
        usage(p, used=0.4, hours_ago=2); usage(p, used=1.0, hours_ago=1)
        self.assertTrue(any("anomaly" in w for w in p.evaluate()["warnings"]))

    def test_scaling_guardrail_blocks(self):
        p = platform(); policy(p); resource(p, replicas=9); usage(p)
        self.assertTrue(any("scaling guardrail" in b
                            for b in p.evaluate()["blockers"]))

    def test_production_scaling_min_rejected(self):
        with self.assertRaises(ValueError):
            policy(platform(), scaling={"min_replicas": 0, "max_replicas": 2})

    def test_budget_only_from_declared_cost(self):
        p = platform()
        policy(p, budget={"amount": 100, "currency": "BRL", "period": "month",
                          "declared_by": "vagner"})
        resource(p); usage(p)
        ev = p.evaluate()
        self.assertEqual(ev["environments"]["production"]["budget"]["status"],
                         "insufficient data")
        usage(p, used=1.0, hours_ago=0,
              declared_cost={"amount": 99, "currency": "BRL",
                             "period": "month", "source": "invoice",
                             "declared_by": "vagner"})
        ev = p.evaluate()
        self.assertEqual(ev["environments"]["production"]["budget"]["status"],
                         "critical")
        self.assertFalse(ev["baseline_ready"])

    def test_cleanup_plan_never_executes_or_touches_production(self):
        p = platform()
        policy(p, env="development",
               scaling={"min_replicas": 0, "max_replicas": 1})
        resource(p, rid="dev-box", env="development",
                 criticality="ephemeral", replicas=1)
        usage(p, rid="dev-box")
        plan = p.cleanup_plan()
        self.assertFalse(plan["executed"])
        self.assertEqual(plan["plan"][0]["resource_id"], "dev-box")
        self.assertTrue(plan["plan"][0]["requires_owner_approval"])
        self.assertEqual(ready_platform().cleanup_plan()["plan"], [])

    def test_usage_unit_mismatch_rejected(self):
        p = platform(); policy(p); resource(p)
        with self.assertRaises(ValueError):
            usage(p, unit="gb")

    def test_store_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "baseline.jsonl")
            p = platform(CostResourceBaselineStore(path))
            policy(p); resource(p); usage(p)
            again = platform(CostResourceBaselineStore(path))
            self.assertTrue(again.evaluate()["baseline_ready"])

    def test_reports(self):
        p = ready_platform()
        self.assertEqual(build_report("summary", p)["status"], "ready")
        self.assertIn("log", build_report("retention", p)
                      ["retention_days"]["production"])
        with self.assertRaises(ValueError):
            build_report("nope", p)

if __name__ == "__main__":
    unittest.main()
