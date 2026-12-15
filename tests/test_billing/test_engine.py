import unittest
from src.billing.engine import BillingEngine

class TestBilling(unittest.TestCase):
    def setUp(self):
        self.e = BillingEngine(webhook_secret="test-only")
    def hook(self, eid="ev1", plan="pessoal", sig=None, etype="payment_confirmed"):
        payload = b"payload"
        return self.e.handle_webhook("a", eid, etype, plan, 100, payload,
                                     sig if sig is not None else self.e.sign(payload))
    def test_gratuito_nao_acessa_pago(self):
        r = self.e.check_quota("a", 1, feature_paid=True)
        self.assertFalse(r["allowed"]); self.assertEqual(r["status"], 402)
    def test_webhook_valido_libera_e_replay_nao_duplica(self):
        self.assertTrue(self.hook()["processed"])
        self.assertEqual(self.e.entitlement("a", 10)["plan"], "pessoal")
        self.assertEqual(self.hook()["reason"], "duplicate")
    def test_webhook_forjado_nao_libera(self):
        r = self.hook(sig="forjada")
        self.assertFalse(r["processed"])
        self.assertEqual(self.e.entitlement("a", 10)["plan"], "gratuito")
    def test_cancelamento_ate_fim_periodo_e_trial_expira(self):
        self.hook(); self.e.cancel("a", 50)
        self.assertEqual(self.e.entitlement("a", 99)["plan"], "pessoal")
        self.assertEqual(self.e.entitlement("a", 101)["plan"], "gratuito")
        self.e.start_trial("b", 0)
        self.assertEqual(self.e.entitlement("b", 31)["plan"], "gratuito")
    def test_inadimplencia_tolerancia_sem_apagar_dados(self):
        self.hook(); self.e.mark_past_due("a")
        self.assertEqual(self.e.entitlement("a", 105)["plan"], "pessoal")
        ent = self.e.entitlement("a", 108)
        self.assertEqual(ent["plan"], "gratuito"); self.assertTrue(ent["data_preserved"])
        self.assertTrue(self.hook(eid="ev2")["processed"])  # reativa
    def test_cota_e_sem_segredo_no_audit(self):
        for _ in range(20): self.e.record_use("a")
        self.assertFalse(self.e.check_quota("a", 1)["allowed"])
        self.assertNotIn("test-only", str(self.e.audit))

if __name__ == "__main__":
    unittest.main()
