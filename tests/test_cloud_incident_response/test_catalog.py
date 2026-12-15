import unittest
from src.cloud_incident_response.catalog import CloudIncidentResponse,LIFECYCLE
class TestCloudIncidentResponse(unittest.TestCase):
    def test_declare_escalation_special(self):
        m=CloudIncidentResponse(); r=m.declare("i1","SEV1","security","ops",provider_request_id="p1",roles={"incident_commander":"a","bogus":"x"})
        self.assertTrue(r["escalation_required"]); self.assertTrue(r["special_handling"])
        self.assertEqual(r["roles"],{"incident_commander":"a"})
        self.assertTrue(m.declare("i1","SEV1","security","ops")["deduplicated"])
        self.assertEqual(m.declare("i2","bogus","api","ops")["status"],"insufficient_data")
    def test_secret_rejected(self):
        m=CloudIncidentResponse()
        self.assertEqual(m.declare("i1","SEV2","api","ops",evidence="password=x")["status"],"rejected_secret")
    def test_lifecycle_order_validation(self):
        m=CloudIncidentResponse(); m.declare("i1","SEV3","api","ops")
        self.assertEqual(m.transition("i1","resolution",validated=True)["decision"],"blocked")
        for s in LIFECYCLE[3:10]: self.assertEqual(m.transition("i1",s)["state"],s)
        self.assertEqual(m.transition("i1","validation")["state"],"validation")
        self.assertEqual(m.transition("i1","resolution")["decision"],"blocked")
        self.assertEqual(m.transition("i1","resolution",validated=True,template="resolution")["state"],"resolution")
    def test_assess(self):
        m=CloudIncidentResponse()
        self.assertEqual(m.assess()["status"],"insufficient_data")
        self.assertEqual(m.assess("high","api","one","some","none","ok",[])["blast_radius"],"one")
    def test_review_actions(self):
        m=CloudIncidentResponse(); m.declare("i1","SEV4","api","ops")
        self.assertEqual(m.review("i1","cause",[{"owner":"a","deadline":"d"}])["decision"],"blocked")
        for s in LIFECYCLE[3:13]: m.transition("i1",s,validated=True)
        self.assertEqual(m.review("i1","cause",[{"owner":"a"}])["decision"],"blocked")
        self.assertTrue(m.review("i1","cause",[{"owner":"a","deadline":"d"}])["blameless"])
    def test_metrics_artifact(self):
        m=CloudIncidentResponse(); m.declare("i1","SEV2","database","ops")
        self.assertEqual(m.metrics(1,5,30,2,0,0)["mttr"],30)
        self.assertEqual(m.metrics()["status"],"insufficient_data")
        a=m.artifact(); self.assertIn("secret_compromise",a["runbooks"]); self.assertFalse(a["secrets_in_artifact"])
if __name__=="__main__": unittest.main()
