import unittest
from src.open_core.engine import OpenCorePlan


class TestOpenCorePlan(unittest.TestCase):
    def setUp(self):
        self.plan = OpenCorePlan()

    def test_vitrine_publica(self):
        self.assertEqual(self.plan.classify("docs")["zone"], "vitrine_publica")

    def test_nucleo_fechado(self):
        self.assertEqual(self.plan.classify("billing")["zone"], "nucleo_fechado")

    def test_desconhecido_insufficient_data(self):
        self.assertEqual(self.plan.classify("xyz")["status"], "insufficient_data")

    def test_segredo_rejeitado(self):
        self.assertEqual(self.plan.classify("api_key")["status"], "insufficient_data")

    def test_sem_mudanca_visibilidade_licenca(self):
        p = self.plan.plan()
        self.assertFalse(p["visibility_changed"])
        self.assertFalse(p["license_created"])
        self.assertIn("paywall_servidor_255", p["revenue_locks"])

    def test_etapa_sensivel_exige_aprovacao(self):
        self.assertFalse(self.plan.can_execute("licenca_proprietaria")["allowed"])
        self.assertTrue(
            self.plan.can_execute("licenca_proprietaria", owner_approved=True)["allowed"])


if __name__ == "__main__":
    unittest.main()
