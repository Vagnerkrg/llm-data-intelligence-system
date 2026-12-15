import unittest

from src.release_promotion.catalog import ReleasePromotion


def promoted():
    rp = ReleasePromotion()
    rp.register("rel-1", "abc123", "sha256:aaa", "1.0.0",
                "evidencia verificada")
    rp.promote("rel-1", "development")
    rp.promote("rel-1", "staging")
    return rp


class TestReleasePromotion(unittest.TestCase):
    def test_sem_dado_insufficient_data(self):
        rp = ReleasePromotion()
        self.assertEqual(rp.register("", "c", "d", "1")["status"],
                         "insufficient_data")
        self.assertFalse(rp.promote("nada", "development")["promoted"])

    def test_artefato_imutavel_e_segredo_rejeitado(self):
        rp = promoted()
        self.assertEqual(
            rp.register("rel-1", "abc123", "sha256:bbb", "1.0.0")
            ["status"], "rejected_immutable")
        self.assertEqual(
            rp.register("rel-2", "c", "d", "1", "token abc")
            ["status"], "rejected_secret")

    def test_ordem_de_promocao_obrigatoria(self):
        rp = ReleasePromotion()
        rp.register("rel-1", "abc", "sha256:aaa", "1.0.0")
        result = rp.promote("rel-1", "production", True, True)
        self.assertEqual(result["status"], "blocked_order")

    def test_production_exige_readiness_e_aprovacao(self):
        rp = promoted()
        self.assertEqual(rp.promote("rel-1", "production")
                         ["status"], "blocked_readiness")
        self.assertEqual(
            rp.promote("rel-1", "production", readiness_pass=True)
            ["status"], "blocked_approval")
        ok = rp.promote("rel-1", "production", readiness_pass=True,
                        approved=True, strategy="canary")
        self.assertTrue(ok["promoted"])
        self.assertEqual(ok["artifact_digest"], "sha256:aaa")

    def test_rollback_so_known_good_aprovado(self):
        rp = promoted()
        rp.promote("rel-1", "production", True, True)
        rp.register("rel-2", "def", "sha256:bbb", "1.0.1")
        self.assertEqual(rp.rollback("rel-1", "rel-2", True)
                         ["status"], "blocked_not_known_good")
        rp.mark_known_good("rel-2", 0.995, 0.001)
        self.assertEqual(rp.rollback("rel-1", "rel-2")
                         ["status"], "blocked_approval")
        self.assertTrue(rp.rollback("rel-1", "rel-2", True)
                        ["rolled_back"])

    def test_artifact_auditavel_sem_rebuild(self):
        artifact = promoted().artifact()
        self.assertFalse(artifact["rebuild_for_production"])
        self.assertFalse(artifact["secrets_in_artifact"])
        self.assertEqual(artifact["environments"],
                         ["development", "staging", "production"])
        self.assertGreaterEqual(artifact["audit_events"], 3)


if __name__ == "__main__":
    unittest.main()
