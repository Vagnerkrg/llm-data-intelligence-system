import unittest
from src.disaster_recovery.catalog import DisasterRecovery
class TestDisasterRecovery(unittest.TestCase):
    def test_objectives_insufficient(self):
        self.assertEqual(DisasterRecovery().objectives()["status"],"insufficient_data")
        d=DisasterRecovery(rto_minutes=240,rpo_minutes=60)
        self.assertEqual(d.objectives()["rto_minutes"],240)
    def test_backup_protected_and_secret(self):
        d=DisasterRecovery()
        self.assertEqual(d.register_backup("database",retention_days=7,checksum="abc")["status"],"rejected_unprotected_backup")
        self.assertEqual(d.register_backup("database",encrypted=True,isolated=True,retention_days=7,checksum="abc",evidence="password=<redacted>")["status"],"rejected_secret")
        r=d.register_backup("database",encrypted=True,isolated=True,verified=True,retention_days=7,checksum="abc")
        self.assertEqual(r["verified"],1)
    def test_restore_order_integrity_approval(self):
        d=DisasterRecovery()
        self.assertEqual(d.restore_plan("full",checksum_ok=False,approved=True)["decision"],"blocked")
        self.assertEqual(d.restore_plan("full",checksum_ok=True)["decision"],"blocked")
        self.assertEqual(d.restore_plan("cross_region",checksum_ok=True,approved=True)["decision"],"denied")
        p=d.restore_plan("full",dependencies=("database",),checksum_ok=True,approved=True)
        self.assertEqual(p["order"][0],"infrastructure"); self.assertEqual(p["order"][-1],"traffic_restoration")
    def test_failover_requires_approval_health(self):
        d=DisasterRecovery()
        self.assertEqual(d.failover("dns")["decision"],"blocked")
        self.assertEqual(d.failover("dns",approved=True)["decision"],"blocked")
        self.assertEqual(d.failover("dns",approved=True,health_ok=True)["decision"],"allowed")
        self.assertEqual(d.failover("bogus",approved=True,health_ok=True)["status"],"insufficient_data")
    def test_tests_metrics_never_compromise_production(self):
        d=DisasterRecovery(rto_minutes=240,rpo_minutes=60)
        self.assertEqual(d.metrics()["status"],"insufficient_data")
        self.assertEqual(d.record_test("restore",True,compromises_production=True)["decision"],"denied")
        d.record_test("backup",True); d.record_test("restore",True,duration_minutes=30,data_loss_minutes=10,downtime_minutes=45)
        d.record_test("failover",False)
        m=d.metrics()
        self.assertEqual(m["restore_success_rate"],1.0); self.assertTrue(m["rto_met"]); self.assertTrue(m["rpo_met"])
    def test_artifact(self):
        a=DisasterRecovery().artifact()
        self.assertIn("failback",a["runbooks"]); self.assertFalse(a["secrets_in_artifact"]); self.assertFalse(a["paid_multi_region"])
if __name__=="__main__": unittest.main()
