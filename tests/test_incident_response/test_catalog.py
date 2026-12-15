import unittest
from src.incident_response.catalog import IncidentResponse


def make(sev="SEV-1"):
    ir = IncidentResponse()
    ir.create("i1", "api", sev, "vagner", detected_at=100,
              correlation_id="c1")
    return ir


class TestIncidentResponse(unittest.TestCase):
    def test_create_escalates_sev1_and_runbook(self):
        ir = IncidentResponse()
        r = ir.create("i1", "security", "SEV-1", "vagner", detected_at=1)
        self.assertTrue(r["escalated"])
        self.assertEqual(r["runbook"], "security_runbook")

    def test_owner_and_type_required(self):
        ir = IncidentResponse()
        self.assertEqual(ir.create("i1", "api", "SEV-3", "")["status"],
                         "insufficient_data")
        self.assertEqual(ir.create("i1", "x", "SEV-3", "v")["status"],
                         "insufficient_data")

    def test_secret_rejected(self):
        ir = IncidentResponse()
        r = ir.create("i1", "api", "SEV-3", "v", evidence="token=abc")
        self.assertEqual(r["status"], "rejected_secret")

    def test_lifecycle_order_and_mitigation(self):
        ir = make()
        self.assertEqual(ir.advance("i1", "recovering")["status"],
                         "blocked_order")
        self.assertTrue(ir.advance("i1", "classified")["advanced"])
        self.assertEqual(ir.advance("i1", "mitigating")["status"],
                         "insufficient_data")
        self.assertTrue(ir.advance("i1", "mitigating",
                                   mitigation="rollback")["advanced"])

    def test_emergency_requires_approval(self):
        ir = make()
        ir.advance("i1", "classified")
        r = ir.advance("i1", "mitigating", mitigation="failover",
                       emergency=True)
        self.assertEqual(r["status"], "blocked_approval")

    def test_resolve_requires_all_validations_and_metrics(self):
        ir = make()
        ir.acknowledge("i1", 160)
        for target, kw in [("classified", {}),
                           ("mitigating", {"mitigation": "restart"}),
                           ("recovering", {}), ("validating", {})]:
            self.assertTrue(ir.advance("i1", target, **kw)["advanced"])
        self.assertTrue(ir.advance("i1", "monitoring", at=400)["advanced"])
        self.assertEqual(ir.advance("i1", "resolved", at=700)["status"],
                         "blocked_validation")
        ir.validate("i1", {"health": True, "data": True, "security": True,
                           "observability": True, "cognitive": True})
        self.assertTrue(ir.advance("i1", "resolved", at=700)["advanced"])
        m = ir.metrics("i1", started_at=40)
        self.assertEqual(m["mttd_seconds"], 60.0)
        self.assertEqual(m["mtta_seconds"], 60.0)
        self.assertEqual(m["mttr_resolve_seconds"], 600.0)
        self.assertTrue(ir.review("i1", "deploy ruim",
                                  ["gate extra"])["reviewed"])


if __name__ == "__main__":
    unittest.main()
