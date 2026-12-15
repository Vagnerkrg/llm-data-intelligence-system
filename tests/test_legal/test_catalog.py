import unittest

from src.legal.catalog import DOCUMENTS, LegalDocs


class TestLegalDocs(unittest.TestCase):
    def test_publicar_exige_revisao_do_dono(self):
        r = LegalDocs().publish("termos_uso", "Termos.")
        self.assertFalse(r["published"])

    def test_cobrar_exige_todos_textos_e_validacao_profissional(self):
        d = LegalDocs()
        self.assertFalse(d.charging_gate()["charging_allowed"])
        for doc in DOCUMENTS:
            d.publish(doc, "Texto revisado.", owner_reviewed=True)
        self.assertFalse(d.charging_gate()["charging_allowed"])
        d.professional_validated = True
        gate = d.charging_gate()
        self.assertTrue(gate["charging_allowed"])
        self.assertEqual(gate["beta_sla"], "melhor_esforco_sem_garantia")

    def test_ler_e_faltante(self):
        d = LegalDocs()
        d.publish("privacidade_lgpd", "Privacidade.", owner_reviewed=True)
        self.assertTrue(d.get("privacidade_lgpd")["found"])
        self.assertEqual(d.get("termos_uso")["status"], "insufficient_data")

    def test_exclusao_exige_confirmacao_e_isola_conta(self):
        d = LegalDocs()
        self.assertFalse(d.request_deletion("conta-1")["deleted"])
        r = d.request_deletion("conta-1", confirmed=True)
        self.assertTrue(r["deleted"])
        self.assertTrue(r["other_accounts_untouched"])
        self.assertEqual(d.request_deletion("")["status"],
                         "insufficient_data")

    def test_segredo_rejeitado_e_documento_desconhecido(self):
        d = LegalDocs()
        self.assertEqual(d.publish("termos_uso", "token abc",
                                   owner_reviewed=True)["status"],
                         "rejected_secret")
        self.assertEqual(d.publish("desconhecido", "x",
                                   owner_reviewed=True)["status"],
                         "insufficient_data")


if __name__ == "__main__":
    unittest.main()
