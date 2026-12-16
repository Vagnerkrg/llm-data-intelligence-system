import sys, tempfile, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.cost_optimization.config import CostOptimizationConfig
from src.cost_optimization.platform import CostOptimizationPlatform
from src.cost_optimization.reports import build_report
from src.cost_optimization.store import AuditStore

def money(amount, currency="USD", period="month"):
    return {"amount": amount, "currency": currency, "period": period,
            "source": "declared-invoice", "declared_by": "owner-a"}

def opp_payload(**over):
    p = {"id": "opp-1", "title": "Right-size worker", "owner": "owner-a",
         "declared_by": "owner-a", "category": "right_sizing",
         "target": "worker-pool", "environment": "production",
         "baseline_cost": money(100.0), "estimated_saving": money(30.0),
         "impacts": {"slo": "no_impact", "security": "no_impact",
                     "reliability": "acceptable", "quality": "no_impact"},
         "rollback_plan": "restore previous size"}
    p.update(over)
    return p

class CostOptimizationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        cfg = CostOptimizationConfig(store_path=str(Path(self.tmp.name) / "audit.jsonl"))
        self.platform = CostOptimizationPlatform(cfg, AuditStore(cfg.store_path))
    def tearDown(self):
        self.tmp.cleanup()
    def _approved(self):
        self.platform.register_opportunity(opp_payload())
        self.platform.analyze("opp-1")
        self.platform.approve("opp-1", {"approver": "approver-b"})
    def _implemented(self):
        self._approved()
        self.platform.record_implementation("opp-1", {"implemented_by": "owner-a", "change_ref": "chg-1"})
        self.platform.begin_verification("opp-1")

    def test_empty_dashboard_insufficient_data(self):
        self.assertEqual(self.platform.dashboard()["status"], "insufficient data")
    def test_register_and_gaps(self):
        r = self.platform.register_opportunity(opp_payload(baseline_cost=None, estimated_saving=None))
        self.assertIn("baseline_cost not declared", r["analysis_gaps"])
    def test_estimate_cannot_exceed_baseline(self):
        with self.assertRaises(ValueError):
            self.platform.register_opportunity(opp_payload(estimated_saving=money(101.0)))
    def test_money_requires_declaration_fields(self):
        bad = money(10.0); del bad["source"]
        with self.assertRaises(ValueError):
            self.platform.register_opportunity(opp_payload(baseline_cost=bad))
    def test_secret_field_rejected(self):
        with self.assertRaises(ValueError):
            self.platform.register_opportunity(opp_payload(api_key="x"))
    def test_approve_requires_independent_approver(self):
        self.platform.register_opportunity(opp_payload())
        self.platform.analyze("opp-1")
        with self.assertRaises(ValueError):
            self.platform.approve("opp-1", {"approver": "owner-a"})
    def test_approve_blocked_by_unknown_impact(self):
        p = opp_payload(); p["impacts"]["slo"] = "unknown"
        self.platform.register_opportunity(p); self.platform.analyze("opp-1")
        with self.assertRaises(ValueError):
            self.platform.approve("opp-1", {"approver": "approver-b"})
    def test_invalid_transition_rejected(self):
        self.platform.register_opportunity(opp_payload())
        with self.assertRaises(ValueError):
            self.platform.record_implementation("opp-1", {"implemented_by": "a", "change_ref": "c"})
    def test_full_cycle_verified_saving_from_declared_only(self):
        self._implemented()
        r = self.platform.verify("opp-1", {"measured_cost": money(75.0),
            "guardrails": {"slo": "pass", "security": "pass", "reliability": "pass", "quality": "pass"}})
        self.assertEqual(r["verdict"], "verified")
        self.assertEqual(r["realized_saving"], 25.0)
        self.assertEqual(r["opportunity"]["verification"]["variance_vs_estimate"], -5.0)
    def test_guardrail_failure_rolls_back(self):
        self._implemented()
        r = self.platform.verify("opp-1", {"measured_cost": money(50.0),
            "guardrails": {"slo": "fail", "security": "pass", "reliability": "pass", "quality": "pass"}})
        self.assertEqual(r["status"], "rolled_back")
        self.assertEqual(r["failed_guardrails"], ["slo"])
    def test_currency_mismatch_insufficient_data(self):
        self._implemented()
        r = self.platform.verify("opp-1", {"measured_cost": money(75.0, currency="BRL"),
            "guardrails": {"slo": "pass", "security": "pass", "reliability": "pass", "quality": "pass"}})
        self.assertEqual(r["status"], "insufficient data")
    def test_exception_rules(self):
        exp = (datetime.now(timezone.utc) + timedelta(days=10)).isoformat()
        r = self.platform.register_exception({"id": "e1", "owner": "a", "justification": "j",
                                              "approver": "b", "expires_at": exp})
        self.assertEqual(r["exception"]["status"], "active")
        with self.assertRaises(ValueError):
            self.platform.register_exception({"id": "e2", "owner": "a", "justification": "j",
                                              "approver": "a", "expires_at": exp})
    def test_review_cadence(self):
        r = self.platform.record_review({"cadence": "monthly_finops_review", "reviewer": "a"})
        self.assertEqual(r["status"], "recorded")
        with self.assertRaises(ValueError):
            self.platform.record_review({"cadence": "yearly", "reviewer": "a"})
    def test_dashboard_aggregates_declared_and_measured(self):
        self._implemented()
        self.platform.verify("opp-1", {"measured_cost": money(75.0),
            "guardrails": {"slo": "pass", "security": "pass", "reliability": "pass", "quality": "pass"}})
        d = self.platform.dashboard()
        self.assertEqual(d["declared_estimated_savings"], {"USD/month": 30.0})
        self.assertEqual(d["measured_realized_savings"], {"USD/month": 25.0})
    def test_replay_restores_state(self):
        self._approved()
        cfg = self.platform.config
        again = CostOptimizationPlatform(cfg, AuditStore(cfg.store_path))
        self.assertEqual(again.opportunities["opp-1"].state, "approved")
    def test_savings_report(self):
        self.platform.register_opportunity(opp_payload())
        r = build_report("savings", self.platform)
        self.assertEqual(r["rows"][0]["realized_saving"], None)

if __name__ == "__main__":
    unittest.main()
