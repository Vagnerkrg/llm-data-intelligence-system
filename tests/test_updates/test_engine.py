import unittest

from src.updates.engine import UpdateChannel


class TestUpdateChannel(unittest.TestCase):
    def setUp(self):
        self.ch = UpdateChannel()
        self.ch.publish("pc_exe", "1.2.0", "Melhorias nas respostas.",
                        owner_approved=True)

    def test_sem_aprovacao_nao_publica(self):
        r = UpdateChannel().publish("pc_exe", "2.0.0", "x")
        self.assertFalse(r["published"])

    def test_pc_avisa_um_clique_preserva_dados(self):
        r = self.ch.check("pc_exe", "1.1.0")
        self.assertTrue(r["update_available"])
        self.assertEqual(r["action"], "notify_one_click")
        self.assertTrue(r["preserve_data"])
        self.assertFalse(r["silent_install"])

    def test_adiar_funciona_menos_critica(self):
        self.assertEqual(self.ch.check("pc_exe", "1.1.0", postponed=True)["action"],
                         "postponed")
        self.ch.publish("pc_exe", "1.3.0", "Correcao de seguranca.",
                        owner_approved=True, critical=True)
        self.assertEqual(self.ch.check("pc_exe", "1.1.0", postponed=True)["action"],
                         "notify_one_click")

    def test_sem_versao_nova_ou_dado_insuficiente(self):
        self.assertFalse(self.ch.check("pc_exe", "1.2.0")["update_available"])
        self.assertEqual(self.ch.check("desconhecido", "1.0")["status"],
                         "insufficient_data")

    def test_instalar_exige_consentimento_e_integridade(self):
        self.assertFalse(self.ch.plan_install("pc_exe")["allowed"])
        self.assertFalse(self.ch.plan_install("pc_exe", consent=True)["allowed"])
        r = self.ch.plan_install("pc_exe", consent=True, integrity_ok=True)
        self.assertTrue(r["allowed"])
        self.assertTrue(r["rollback_on_failure"])

    def test_segredo_rejeitado_e_celular_avisa(self):
        self.assertEqual(self.ch.publish("celular_saas", "1.0.0", "token abc",
                                         owner_approved=True)["status"],
                         "rejected_secret")
        self.ch.publish("celular_saas", "1.0.0", "Novo visual.",
                        owner_approved=True)
        self.assertEqual(self.ch.check("celular_saas", "0.9.0")["action"],
                         "notify_store_in_app")


if __name__ == "__main__":
    unittest.main()
