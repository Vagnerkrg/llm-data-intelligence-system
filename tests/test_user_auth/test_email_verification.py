"""Gaps #346: verificacao de e-mail segura.

Resposta generica anti-enumeracao, token opaco guardado so como
hash com expiracao e uso unico, novo token invalida o anterior,
entrega somente pelo canal configurado (duble local, sem rede),
fail-closed sem canal e exigencia opt-in desligada por padrao.
"""
import json
import os
import tempfile
import time
import unittest

os.environ.setdefault("LLM_API_KEY", "test-full-key")
os.environ.setdefault("LLM_API_KEY_READONLY", "test-read-key")

from fastapi.testclient import TestClient  # noqa: E402

from src.api.app import app  # noqa: E402
from src.api.dependencies import get_user_auth_store  # noqa: E402
from src.api.routes_user_auth import (  # noqa: E402
    reset_login_attempts,
    set_email_verification_delivery,
)
from src.user_auth.store import UserAuthStore  # noqa: E402

PASSWORD = "senha-forte-123"
EMAIL = "ana@empresa.example"
ENV_KEYS = (
    "LLM_API_KEY", "LLM_API_KEY_READONLY", "LLM_ACCOUNT_API_KEYS",
    "LLM_USER_AUTH_DIR", "LLM_USER_AUTH_PBKDF2_ITERATIONS",
    "LLM_EMAIL_VERIFICATION_TTL_SECONDS",
    "LLM_EMAIL_VERIFICATION_DELIVERY_ENABLED",
    "LLM_REQUIRE_EMAIL_VERIFICATION",
)


class TestEmailVerification(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._env = {k: os.environ.get(k) for k in ENV_KEYS}
        os.environ["LLM_API_KEY"] = "test-full-key"
        os.environ["LLM_API_KEY_READONLY"] = "test-read-key"
        os.environ["LLM_ACCOUNT_API_KEYS"] = json.dumps(
            {"conta-a": "key-a"})
        os.environ["LLM_USER_AUTH_DIR"] = self.tmp.name
        os.environ["LLM_USER_AUTH_PBKDF2_ITERATIONS"] = "1000"
        os.environ.pop("LLM_EMAIL_VERIFICATION_TTL_SECONDS", None)
        os.environ["LLM_EMAIL_VERIFICATION_DELIVERY_ENABLED"] = "1"
        os.environ.pop("LLM_REQUIRE_EMAIL_VERIFICATION", None)
        self._overrides = dict(app.dependency_overrides)
        app.dependency_overrides.clear()
        self.store = UserAuthStore(root=self.tmp.name)
        self.store.register("conta-a", EMAIL, PASSWORD)
        app.dependency_overrides[get_user_auth_store] = (
            lambda: self.store)
        self.delivered = []
        set_email_verification_delivery(
            lambda email, token, expires_at: self.delivered.append(
                (email, token, expires_at)))
        reset_login_attempts()
        self.client = TestClient(app)

    def tearDown(self):
        set_email_verification_delivery(None)
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self._overrides)
        for key, value in self._env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.tmp.cleanup()

    def _request(self, email=EMAIL):
        return self.client.post(
            "/api/v1/auth/email-verification/request",
            json={"email": email})

    def _confirm(self, token):
        return self.client.post(
            "/api/v1/auth/email-verification/confirm",
            json={"token": token})

    def _login(self):
        return TestClient(app).post(
            "/api/v1/auth/login",
            json={"email": EMAIL, "password": PASSWORD})

    def _raw_file(self):
        with open(os.path.join(self.tmp.name, "users.json"),
                  encoding="utf-8") as fh:
            return fh.read()

    def test_solicitacao_generica_exista_ou_nao(self):
        existing = self._request()
        missing = self._request("ninguem@empresa.example")
        invalid = self._request("sem-arroba")
        self.assertEqual(existing.status_code, 202)
        self.assertEqual(existing.json(), missing.json())
        self.assertEqual(existing.json(), invalid.json())
        self.assertEqual(len(self.delivered), 1)
        token = self.delivered[0][1]
        self.assertNotIn(token, existing.text)
        self.assertNotIn(token, self._raw_file())
        self.assertNotIn(EMAIL, existing.text)

    def test_sem_canal_configurado_nao_emite_token(self):
        set_email_verification_delivery(None)
        response = self._request()
        self.assertEqual(response.status_code, 202)
        self.assertEqual(self.delivered, [])
        data = json.loads(self._raw_file())
        self.assertEqual(data.get("email_verifications", []), [])
        os.environ.pop(
            "LLM_EMAIL_VERIFICATION_DELIVERY_ENABLED", None)
        set_email_verification_delivery(
            lambda *args: self.delivered.append(args))
        self.assertEqual(self._request().status_code, 202)
        self.assertEqual(self.delivered, [])

    def test_verificacao_marca_estado_e_me_reflete(self):
        login = self._login()
        self.assertEqual(login.status_code, 200)
        self.assertFalse(login.json()["email_verified"])
        session_token = login.cookies.get("pa_session")
        self._request()
        token = self.delivered[0][1]
        done = self._confirm(token)
        self.assertEqual(done.status_code, 200)
        self.assertTrue(done.json()["email_verified"])
        self.assertNotIn(token, done.text)
        me = TestClient(app).get(
            "/api/v1/auth/me",
            headers={"X-Session-Token": session_token})
        self.assertEqual(me.status_code, 200)
        self.assertTrue(me.json()["email_verified"])

    def test_token_uso_unico_e_invalido_genericos(self):
        self._request()
        token = self.delivered[0][1]
        self.assertEqual(self._confirm(token).status_code, 200)
        reused = self._confirm(token)
        invalid = self._confirm("token-que-nao-existe")
        self.assertEqual(reused.status_code, 400)
        self.assertEqual(reused.json(), invalid.json())

    def test_novo_token_invalida_anterior(self):
        self._request()
        first = self.delivered[0][1]
        self._request()
        second = self.delivered[1][1]
        self.assertNotEqual(first, second)
        self.assertEqual(self._confirm(first).status_code, 400)
        self.assertEqual(self._confirm(second).status_code, 200)

    def test_token_expirado_generico(self):
        self._request()
        token = self.delivered[0][1]
        path = os.path.join(self.tmp.name, "users.json")
        data = json.load(open(path, encoding="utf-8"))
        data["email_verifications"][0]["expires_at"] = (
            int(time.time()) - 1)
        json.dump(data, open(path, "w", encoding="utf-8"))
        expired = self._confirm(token)
        invalid = self._confirm("token-que-nao-existe")
        self.assertEqual(expired.status_code, 400)
        self.assertEqual(expired.json(), invalid.json())

    def test_ja_verificado_nao_recebe_novo_token(self):
        self._request()
        self.assertEqual(
            self._confirm(self.delivered[0][1]).status_code, 200)
        again = self._request()
        self.assertEqual(again.status_code, 202)
        self.assertEqual(len(self.delivered), 1)

    def test_falha_de_entrega_invalida_token(self):
        captured = []

        def broken(email, token, expires_at):
            captured.append(token)
            raise RuntimeError("canal fora do ar")

        set_email_verification_delivery(broken)
        response = self._request()
        self.assertEqual(response.status_code, 202)
        self.assertEqual(len(captured), 1)
        self.assertEqual(self._confirm(captured[0]).status_code, 400)

    def test_arquivo_antigo_sem_email_verifications_compativel(self):
        # Arquivo no formato anterior (sem a chave nova nem o campo).
        path = os.path.join(self.tmp.name, "users.json")
        data = json.load(open(path, encoding="utf-8"))
        data.pop("email_verifications", None)
        data["users"][0].pop("email_verified", None)
        data["users"][0].pop("email_verified_at", None)
        json.dump(data, open(path, "w", encoding="utf-8"))
        self.assertEqual(self._request().status_code, 202)
        token = self.delivered[0][1]
        self.assertEqual(self._confirm(token).status_code, 200)
        self.assertEqual(self._login().status_code, 200)

    def test_legado_sem_chaves_por_conta(self):
        os.environ.pop("LLM_ACCOUNT_API_KEYS", None)
        self.assertEqual(self._request().status_code, 202)
        token = self.delivered[0][1]
        self.assertEqual(self._confirm(token).status_code, 200)
        self.assertEqual(self._login().status_code, 200)

    def test_exigencia_opt_in_bloqueia_e_depois_libera(self):
        # Desligada por padrao: login funciona sem verificar.
        self.assertEqual(self._login().status_code, 200)
        os.environ["LLM_REQUIRE_EMAIL_VERIFICATION"] = "1"
        blocked = self._login()
        self.assertEqual(blocked.status_code, 401)
        self._request()
        token = self.delivered[0][1]
        self.assertEqual(self._confirm(token).status_code, 200)
        allowed = self._login()
        self.assertEqual(allowed.status_code, 200)
        self.assertTrue(allowed.json()["email_verified"])

    def test_rate_limit_solicitacao(self):
        codes = [self._request().status_code for _ in range(6)]
        self.assertEqual(codes[:5], [202] * 5)
        self.assertEqual(codes[5], 429)

    def test_rate_limit_confirmacao(self):
        codes = [self._confirm("token-invalido").status_code
                 for _ in range(11)]
        self.assertEqual(codes[:10], [400] * 10)
        self.assertEqual(codes[10], 429)


if __name__ == "__main__":
    unittest.main()
