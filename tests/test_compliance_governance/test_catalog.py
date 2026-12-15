import unittest
from src.compliance_governance.catalog import ComplianceGovernance, AREAS

class TestComplianceGovernance(unittest.TestCase):
    def test_record_requires_fields_and_timestamp(self):
        g=ComplianceGovernance()
        self.assertEqual(g.record("v","api","deploy","prod","ok")["status"],"insufficient_data")
        self.assertTrue(g.record("v","api","deploy","prod","ok",timestamp=1,correlation_id="c1",execution_id="e1")["recorded"])
    def test_secret_rejected(self):
        g=ComplianceGovernance()
        self.assertEqual(g.record("v","api","x","y","ok",timestamp=1,evidence="token=<redacted>")["status"],"rejected_secret")
    def test_policy_denial_creates_violation_alert_audit(self):
        g=ComplianceGovernance()
        r=g.evaluate_policy("deploy_production",False,actor="v",reason="sem aprovacao")
        self.assertEqual(r["decision"],"denied"); self.assertTrue(r["violation"]["alert"])
        self.assertEqual(g.query(action="policy_violation")["count"],1)
    def test_compliance_checks_all_areas(self):
        g=ComplianceGovernance()
        for a in AREAS: g.compliance_check(a,True)
        self.assertEqual(g.compliance_check("data",True)["missing"],[])
        self.assertEqual(g.compliance_check("x",True)["status"],"insufficient_data")
    def test_integrity_chain_and_tamper(self):
        g=ComplianceGovernance()
        g.record("v","api","a","r","ok",timestamp=1); g.record("v","api","b","r","ok",timestamp=2)
        self.assertTrue(g.verify_integrity()["valid"])
        g.events[0]["action"]="tampered"; self.assertFalse(g.verify_integrity()["valid"])
    def test_artifact_governance_and_retention(self):
        g=ComplianceGovernance(); art=g.artifact()
        self.assertIn("human_oversight",art["ai_governance"]); self.assertEqual(art["retention_days"]["audit"],365); self.assertFalse(art["secrets_in_artifact"])

if __name__=="__main__": unittest.main()
