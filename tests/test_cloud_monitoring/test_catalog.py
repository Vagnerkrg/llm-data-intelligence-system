import unittest
from src.cloud_monitoring.catalog import CloudMonitoring
class TestCloudMonitoring(unittest.TestCase):
    def test_raise_dedup_correlation(self):
        m=CloudMonitoring()
        r=m.raise_alert("a1","CRITICAL","metrics","ops",correlation={"execution_id":"e1","bogus":"x"},cooldown_minutes=15)
        self.assertTrue(r["escalation_required"]); self.assertEqual(r["correlation"],{"execution_id":"e1"})
        self.assertTrue(m.raise_alert("a1","CRITICAL","metrics","ops")["deduplicated"])
        self.assertEqual(m.raise_alert("a2","bogus","metrics","ops")["status"],"insufficient_data")
    def test_secret_rejected(self):
        m=CloudMonitoring()
        self.assertEqual(m.raise_alert("a1","HIGH","logs","ops",evidence="password=<redacted>")["status"],"rejected_secret")
        self.assertEqual(m.dashboard("api",{"k":"token=<redacted>"})["status"],"rejected_secret")
    def test_lifecycle_validation_suppression(self):
        m=CloudMonitoring(); m.raise_alert("a1","CRITICAL","events","ops")
        self.assertEqual(m.transition("a1","suppressed")["decision"],"denied")
        self.assertEqual(m.transition("a1","resolved")["decision"],"blocked")
        self.assertEqual(m.transition("a1","acknowledged")["state"],"acknowledged")
        self.assertEqual(m.transition("a1","resolved",validated=True)["state"],"resolved")
    def test_health(self):
        m=CloudMonitoring()
        self.assertEqual(m.health()["status"],"insufficient_data")
        r=m.health({"liveness":True,"readiness":False,"api":True})
        self.assertFalse(r["healthy"]); self.assertEqual(r["failed"],["readiness"])
        self.assertTrue(m.health({"liveness":True,"readiness":True})["healthy"])
    def test_dashboard_and_slo(self):
        m=CloudMonitoring()
        self.assertEqual(m.dashboard("system_overview",{"availability":99.9})["dashboard"],"system_overview")
        self.assertEqual(m.dashboard("bogus",{"a":1})["status"],"insufficient_data")
        self.assertEqual(m.slo(99.9,15,5,95)["coverage"],95)
        self.assertEqual(m.slo(101,15,5,95)["decision"],"blocked")
    def test_artifact(self):
        m=CloudMonitoring(); m.raise_alert("a1","WARNING","costs","ops")
        a=m.artifact(); self.assertIn("cognitive_runtime",a["dashboards"])
        self.assertEqual(a["active_alerts"],1); self.assertFalse(a["secrets_in_artifact"])
if __name__=="__main__": unittest.main()
