import unittest

from src.beta_launch.catalog import CRITERIA, BetaLaunch


class TestBetaLaunch(unittest.TestCase):
    def test_convite_so_opt_in_sem_spam_e_sem_repetir(self):
        beta = BetaLaunch()
        self.assertFalse(beta.invite("a@x.com", False)["invited"])
        self.assertTrue(beta.invite("a@x.com", True)["invited"])
        self.assertEqual(beta.invite("a@x.com", True)["reason"],
                         "ja_convidado")
        self.assertEqual(beta.invite("", True)["status"],
                         "insufficient_data")

    def test_opt_out_e_limite_do_beta(self):
        beta = BetaLaunch(beta_limit=1)
        beta.invite("a@x.com", True)
        self.assertEqual(beta.invite("b@x.com", True)["reason"],
                         "beta_cheio")
        beta.opt_out("a@x.com")
        self.assertEqual(beta.invite("a@x.com", True)["reason"],
                         "opt_out_respeitado")
        self.assertTrue(beta.invite("b@x.com", True)["invited"])

    def test_onboarding_e_feedback_priorizado(self):
        beta = BetaLaunch()
        self.assertFalse(beta.onboard("a@x.com")["onboarded"])
        beta.invite("a@x.com", True)
        self.assertTrue(beta.onboard("a@x.com")["onboarded"])
        beta.record_feedback("a@x.com", "melhorar exportacao", 4)
        beta.record_feedback("a@x.com", "resposta errada", 1)
        queue = beta.feedback_queue()
        self.assertEqual(queue[0]["text"], "resposta errada")
        self.assertEqual(
            beta.record_feedback("a@x.com", "token x")["status"],
            "rejected_secret")

    def test_cobrar_bloqueado_sem_criterios(self):
        beta = BetaLaunch()
        ready = beta.charge_readiness()
        self.assertFalse(ready["ready_to_charge"])
        self.assertEqual(ready["missing"], list(CRITERIA))

    def test_cobrar_exige_assinatura_do_vagner(self):
        beta = BetaLaunch()
        for criterion in CRITERIA:
            beta.prove(criterion, "evidencia verificada")
        self.assertFalse(beta.charge_readiness()["ready_to_charge"])
        self.assertFalse(beta.sign_checklist("outra pessoa")["signed"])
        self.assertTrue(beta.sign_checklist("Vagner")["signed"])
        self.assertTrue(beta.charge_readiness()["ready_to_charge"])

    def test_evidencia_invalida_e_readiness(self):
        beta = BetaLaunch()
        self.assertEqual(beta.prove("nada", "x")["status"],
                         "insufficient_data")
        self.assertEqual(beta.prove("qualidade_alvo", "")["status"],
                         "insufficient_data")
        ready = beta.readiness()
        self.assertEqual(ready["criteria"], list(CRITERIA))
        self.assertFalse(ready["spam"])


if __name__ == "__main__":
    unittest.main()
