import tempfile
import unittest
from pathlib import Path

from src.client_learning.store import ClientLearningStore


class TestClientLearningStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ClientLearningStore(root=self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_sem_consentimento_processa_mas_nao_aprende(self):
        out = self.store.ingest_spreadsheet(
            "a", "corporate", "vendas.csv",
            [{"produto": "leite", "valor": "10,50"}])
        self.assertFalse(out["learned"])
        self.assertEqual(out["quality"]["rows_kept"], 1)
        profile = self.store.profile("a", "corporate")
        self.assertEqual(profile["spreadsheets"], {})
        self.assertFalse(
            self.store.teach("a", "corporate", "code", "LT", "leite")
            ["learned"])

    def test_aprende_planilha_sinonimo_codigo_e_pergunta(self):
        self.store.set_consent("a", "corporate", True)
        out = self.store.ingest_spreadsheet(
            "a", "corporate", "vendas.csv",
            [{"produto": "LT", "valor": "10,50"},
             {"produto": "leite", "valor": "20,00"}],
            category_map={"LT": "leite"})
        self.assertTrue(out["learned"])
        self.assertEqual(
            self.store.resolve("a", "corporate", "lt")["value"], "leite")
        self.store.teach("a", "corporate", "code", "CX12", "caixa 12un")
        self.assertEqual(
            self.store.resolve("a", "corporate", "CX12")["value"],
            "caixa 12un")
        self.store.record_question("a", "corporate", "consumo de leite?")
        r = self.store.record_question(
            "a", "corporate", "Consumo de leite?")
        self.assertEqual(r["count"], 2)
        profile = self.store.profile("a", "corporate")
        self.assertIn("vendas.csv", profile["spreadsheets"])
        self.assertEqual(profile["themes"]["consumo"], 2)
        # Linhas brutas nao ficam guardadas no perfil aprendido.
        self.assertNotIn("10,50", str(profile))

    def test_isolamento_conta_e_contexto_e_persistencia(self):
        self.store.set_consent("a", "corporate", True)
        self.store.teach("a", "corporate", "code", "CX12", "caixa 12un")
        self.store.set_consent("b", "corporate", True)
        self.store.set_consent("a", "personal", True)
        self.assertEqual(
            self.store.resolve("b", "corporate", "CX12")["status"],
            "insufficient_data")
        self.assertEqual(
            self.store.resolve("a", "personal", "CX12")["status"],
            "insufficient_data")
        # Nova instancia le do disco: aprendizado persiste isolado.
        again = ClientLearningStore(root=self.tmp.name)
        self.assertEqual(
            again.resolve("a", "corporate", "CX12")["value"],
            "caixa 12un")
        # Nome de arquivo nao expoe a conta.
        names = [p.name for p in Path(self.tmp.name).glob("*.json")]
        self.assertTrue(names)
        self.assertNotIn("a", [n.split(".")[0] for n in names])

    def test_apagar_com_erase_e_contexto_invalido(self):
        self.store.set_consent("a", "corporate", True)
        self.store.teach("a", "corporate", "code", "X", "y")
        self.store.set_consent("a", "corporate", False, erase=True)
        self.assertEqual(
            self.store.resolve("a", "corporate", "X")["status"],
            "sem_consentimento")
        with self.assertRaises(ValueError):
            self.store.profile("a", "outro")


if __name__ == "__main__":
    unittest.main()
