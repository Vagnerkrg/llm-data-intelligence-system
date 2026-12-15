import unittest

from src.ops_recovery.catalog import RUNBOOK, OpsRecovery


class TestOpsRecovery(unittest.TestCase):
    def test_backup_e_restore_demonstrado_com_checksum(self):
        ops = OpsRecovery()
        made = ops.backup("diario", b"dados-do-cliente")
        self.assertTrue(made["backed_up"])
        restored = ops.restore("diario", made["checksum"])
        self.assertTrue(restored["restored"])
        self.assertEqual(restored["payload"], b"dados-do-cliente")

    def test_restore_checksum_errado_e_ausente(self):
        ops = OpsRecovery()
        ops.backup("diario", b"abc")
        self.assertFalse(ops.restore("diario", "0" * 64)["restored"])
        self.assertEqual(ops.restore("nada")["status"],
                         "insufficient_data")

    def test_alerta_so_problema_novo_e_recuperacao(self):
        ops = OpsRecovery()
        self.assertIsNone(ops.observe("api", True)["alert"])
        self.assertEqual(ops.observe("api", False)["alert"],
                         "problema_novo")
        self.assertIsNone(ops.observe("api", False)["alert"])
        self.assertEqual(ops.observe("api", True)["alert"], "recuperado")

    def test_saude_sem_amostra_e_degradada(self):
        ops = OpsRecovery()
        self.assertEqual(ops.health()["status"], "insufficient_data")
        ops.observe("disco", False)
        health = ops.health()
        self.assertEqual(health["status"], "degradado")
        self.assertEqual(health["down"], ["disco"])

    def test_segredo_rejeitado_e_sinal_desconhecido(self):
        ops = OpsRecovery()
        self.assertEqual(ops.backup("x", b"token abc")["status"],
                         "rejected_secret")
        self.assertEqual(ops.observe("rede", True)["status"],
                         "insufficient_data")
        self.assertEqual(ops.backup("", b"")["status"],
                         "insufficient_data")

    def test_runbook_completo_sem_dr_pago(self):
        ready = OpsRecovery().readiness()
        self.assertEqual(ready["runbook_sections"], list(RUNBOOK))
        self.assertFalse(ready["paid_dr"])
        self.assertEqual(ready["alert_policy"],
                         "problema_novo_e_recuperacao")


if __name__ == "__main__":
    unittest.main()
