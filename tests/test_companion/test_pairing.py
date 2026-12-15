import json
import unittest

from src.companion.pairing import (
    PairingManager, companion_role, companion_status,
)


class TestPairing(unittest.TestCase):
    def setUp(self):
        self.m = PairingManager(invite_ttl_seconds=300,
                                session_ttl_seconds=3600, max_attempts=3)

    def _invite(self, now=1000.0):
        return self.m.create_invite("u1", "owner", "corporate", now=now)

    def test_qr_sem_segredo_de_acesso(self):
        inv = self._invite()
        payload = json.loads(inv["qr_payload"])
        self.assertEqual(payload["type"], "pergunta-ai-companion")
        for forbidden in ("password", "api_key", "host", "port", "ip"):
            self.assertNotIn(forbidden, payload)

    def test_fluxo_completo_e_revogacao(self):
        inv = self._invite()
        token = json.loads(inv["qr_payload"])["token"]
        claim = self.m.claim(inv["pairing_id"], token, "iPhone", now=1010)
        self.assertEqual(claim["state"], "pending_pc_confirmation")
        approved = self.m.approve(inv["pairing_id"], now=1020)
        auth = self.m.authenticate(approved["session_token"], now=1030)
        self.assertEqual(auth["context"], "corporate")
        self.m.revoke(approved["device_id"])
        self.assertIsNone(
            self.m.authenticate(approved["session_token"], now=1040))

    def test_uso_unico_e_expirado_recusados(self):
        inv = self._invite()
        token = json.loads(inv["qr_payload"])["token"]
        self.m.claim(inv["pairing_id"], token, "iPhone", now=1010)
        with self.assertRaises(PermissionError):
            self.m.claim(inv["pairing_id"], token, "Outro", now=1011)
        inv2 = self._invite()
        token2 = json.loads(inv2["qr_payload"])["token"]
        with self.assertRaises(PermissionError):
            self.m.claim(inv2["pairing_id"], token2, "iPhone", now=9999)

    def test_codigo_manual_e_bloqueio(self):
        inv = self._invite()
        claim = self.m.claim(inv["pairing_id"], inv["manual_code"].lower(),
                             "Android", now=1010)
        self.assertEqual(claim["device"], "Android")
        inv2 = self._invite()
        for _ in range(3):
            with self.assertRaises(PermissionError):
                self.m.claim(inv2["pairing_id"], "errado", "X", now=1010)
        with self.assertRaises(PermissionError):
            self.m.claim(inv2["pairing_id"], "errado", "X", now=1010)

    def test_papeis_e_pc_indisponivel(self):
        self.assertEqual(companion_role("member"), "read_only")
        with self.assertRaises(PermissionError):
            self.m.create_invite("u2", "member", "personal", now=1000)
        status = companion_status(False)
        self.assertEqual(status["state"], "pc_unavailable")
        self.assertFalse(status["can_ask"])

    def test_auditoria_sem_token(self):
        inv = self._invite()
        token = json.loads(inv["qr_payload"])["token"]
        self.m.claim(inv["pairing_id"], token, "iPhone", now=1010)
        self.assertNotIn(token, json.dumps(self.m.audit))
        self.assertNotIn(inv["manual_code"], json.dumps(self.m.audit))


if __name__ == "__main__":
    unittest.main()
