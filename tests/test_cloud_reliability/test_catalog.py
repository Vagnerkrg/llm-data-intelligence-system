import unittest
from src.cloud_reliability.catalog import CloudReliability
class TestCloudReliability(unittest.TestCase):
    def setUp(self):
        self.m=CloudReliability(); self.m.define_slo("api-avail","availability",0.99,30,"ops",critical=True)
    def test_define_budget(self):
        r=self.m.slos["api-avail"]; self.assertAlmostEqual(r["error_budget"],0.01)
        self.assertEqual(self.m.define_slo("x","bogus",0.99,30,"ops")["status"],"insufficient_data")
        self.assertEqual(self.m.define_slo("y","latency",1.5,30,"ops")["status"],"insufficient_data")
    def test_healthy(self):
        e=self.m.evaluate("api-avail",999,1000,latencies_ms=[10,20,30,40])
        self.assertEqual(e["state"],"healthy"); self.assertEqual(e["gate"],"release_allowed")
        self.assertIn("p95",e["latency"])
    def test_exhausted_freeze_alerts(self):
        e=self.m.evaluate("api-avail",900,1000)
        self.assertEqual(e["state"],"exhausted"); self.assertEqual(e["gate"],"change_freeze")
        self.assertIn("budget_exhaustion",e["alerts"]); self.assertTrue(e["fast_burn"])
    def test_insufficient_and_secret(self):
        self.assertEqual(self.m.evaluate("api-avail")["status"],"insufficient_data")
        self.assertEqual(self.m.define_slo("z","latency",0.95,30,"ops",evidence="password=<redacted>")["status"],"rejected_secret")
    def test_exception_report(self):
        self.assertTrue(self.m.exception("e1","api-avail","lead","2027-01-01","migration")["auditable"])
        self.assertEqual(self.m.exception("e2","api-avail",None,"2027-01-01","x")["status"],"insufficient_data")
        e=self.m.evaluate("api-avail",900,1000); r=self.m.report("api-avail",e,"2026-12")
        self.assertTrue(r["actions_required"]); self.assertTrue(r["monthly_review"])
    def test_artifact(self):
        a=self.m.artifact(); self.assertIn("ci_cd",a["integrations"]); self.assertIn("failure_injection",a["tests"])
        self.assertFalse(a["secrets_in_artifact"])
if __name__=="__main__": unittest.main()
