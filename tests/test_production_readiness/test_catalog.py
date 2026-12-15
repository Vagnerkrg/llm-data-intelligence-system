import unittest

from src.production_readiness.catalog import CHECKS, ProductionReadinessGate


def full_gate():
    gate = ProductionReadinessGate()
    for check in CHECKS:
        gate.record(check, True, "evidencia verificada")
    return gate


class TestProductionReadinessGate(unittest.TestCase):
    def test_sem_evidencia_insufficient_data_bloqueia(self):
        result = ProductionReadinessGate().evaluate()
        self.assertEqual(result["verdict"], "insufficient_data")
        self.assertTrue(result["deployment_blocked"])
        self.assertEqual(result["missing"], list(CHECKS))

    def test_todos_passando_pass(self):
        result = full_gate().evaluate()
        self.assertEqual(result["verdict"], "PASS")
        self.assertFalse(result["deployment_blocked"])

    def test_falha_critica_bloqueia_com_remediacao(self):
        gate = full_gate()
        gate.record("security", False, "scan falhou")
        result = gate.evaluate()
        self.assertEqual(result["verdict"], "FAIL")
        self.assertIn("security", result["failures"])
        self.assertTrue(result["remediation"])

    def test_warning_nao_mascara_failure(self):
        gate = full_gate()
        gate.record("dashboards", False, "dashboard ausente")
        result = gate.evaluate()
        self.assertEqual(result["verdict"], "FAIL")
        self.assertTrue(result["deployment_blocked"])
        self.assertIn("dashboards", result["warnings"])

    def test_evidencia_invalida_e_segredo_rejeitados(self):
        gate = ProductionReadinessGate()
        self.assertEqual(gate.record("nada", True, "x")["status"],
                         "insufficient_data")
        self.assertEqual(gate.record("health", True, "")["status"],
                         "insufficient_data")
        self.assertEqual(
            gate.record("health", True, "token abc")["status"],
            "rejected_secret")

    def test_artifact_auditavel_sem_destruicao(self):
        artifact = full_gate().artifact()
        self.assertEqual(artifact["verdict"], "PASS")
        self.assertEqual(artifact["audit_events"], len(CHECKS))
        self.assertFalse(artifact["destructive"])
        self.assertEqual(set(artifact["evidence"]), set(CHECKS))


if __name__ == "__main__":
    unittest.main()
