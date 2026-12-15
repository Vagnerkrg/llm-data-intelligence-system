import unittest

from src.user_docs.catalog import SECTIONS, UserDocs


class TestUserDocs(unittest.TestCase):
    def test_publicar_exige_revisao_do_dono(self):
        r = UserDocs().publish("pt", "faq", "Perguntas frequentes.")
        self.assertFalse(r["published"])

    def test_publicar_e_ler_pt_en(self):
        d = UserDocs()
        self.assertTrue(d.publish("pt", "upload", "Envie sua planilha.",
                                  owner_reviewed=True)["published"])
        self.assertTrue(d.get("pt", "upload")["found"])
        self.assertFalse(d.get("en", "upload")["found"])

    def test_cobertura_incompleta_lista_faltantes(self):
        c = UserDocs().coverage()
        self.assertFalse(c["complete"])
        self.assertEqual(len(c["missing"]), 2 * len(SECTIONS))
        self.assertFalse(c["price_invented"])

    def test_cobertura_completa(self):
        d = UserDocs()
        for loc in ("pt", "en"):
            for sec in SECTIONS:
                d.publish(loc, sec, "Texto do guia.", owner_reviewed=True)
        self.assertTrue(d.coverage()["complete"])

    def test_segredo_rejeitado_e_dado_insuficiente(self):
        d = UserDocs()
        self.assertEqual(d.publish("pt", "faq", "token abc",
                                   owner_reviewed=True)["status"],
                         "rejected_secret")
        self.assertEqual(d.publish("fr", "faq", "x",
                                   owner_reviewed=True)["status"],
                         "insufficient_data")
        self.assertEqual(d.get("pt", "desconhecida")["status"],
                         "insufficient_data")


if __name__ == "__main__":
    unittest.main()
