import unittest

from src.insights.engine import InsightsEngine


class TestInsights(unittest.TestCase):
    def setUp(self):
        self.e = InsightsEngine()

    def test_sem_consentimento_nada_registra(self):
        r = self.e.record_question("a", "corporate", "consumo de leite?")
        self.assertFalse(r["recorded"])
        self.assertEqual(self.e.insights("a", "corporate")["status"],
                         "sem_consentimento")

    def test_consumo_com_fonte_e_proposta(self):
        self.e.set_consent("a", "corporate", True)
        self.e.record_metric("a", "corporate", "litros_leite", "2026-11",
                             1200, "compras.csv")
        self.e.record_metric("a", "corporate", "litros_leite", "2026-12",
                             1350, "compras.csv")
        out = self.e.insights("a", "corporate")
        self.assertEqual(out["status"], "ok")
        ins = out["insights"][0]
        self.assertEqual(ins["total"], 2550.0)
        self.assertEqual(ins["sources"], ["compras.csv"])
        self.assertIn("proposal", ins)

    def test_isolamento_contas_e_contextos(self):
        self.e.set_consent("a", "corporate", True)
        self.e.record_metric("a", "corporate", "litros_leite", "2026-11",
                             100, "x.csv")
        self.e.record_metric("a", "corporate", "litros_leite", "2026-12",
                             100, "x.csv")
        self.e.set_consent("b", "corporate", True)
        self.assertEqual(self.e.insights("b", "corporate")["status"],
                         "insufficient_data")
        self.e.set_consent("a", "personal", True)
        self.assertEqual(self.e.insights("a", "personal")["status"],
                         "insufficient_data")

    def test_insufficient_e_silenciar_e_apagar(self):
        self.e.set_consent("a", "corporate", True)
        self.assertEqual(self.e.insights("a", "corporate")["status"],
                         "insufficient_data")
        self.e.record_metric("a", "corporate", "m", "2026-11", 1, "f")
        self.e.record_metric("a", "corporate", "m", "2026-12", 2, "f")
        self.e.feedback("a", "corporate", "consumo", "silenciar")
        self.assertEqual(self.e.insights("a", "corporate")["status"],
                         "insufficient_data")
        self.e.set_consent("a", "corporate", False, erase=True)
        self.assertEqual(self.e.insights("a", "corporate")["status"],
                         "sem_consentimento")

    def test_tema_sem_conteudo_bruto(self):
        self.e.set_consent("a", "corporate", True)
        self.e.record_question("a", "corporate",
                               "qual fornecedor de leite?", ["c.csv"])
        r = self.e.record_question("a", "corporate",
                                   "negociar com fornecedor?", ["c.csv"])
        self.assertEqual(r["theme"], "fornecedores")
        out = self.e.insights("a", "corporate")
        self.assertTrue(any(i["type"] == "tema_recorrente"
                            for i in out["insights"]))


if __name__ == "__main__":
    unittest.main()
