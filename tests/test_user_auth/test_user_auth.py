"""Gaps #346: cadastro/login com senha e sessao.

Senha so como PBKDF2 com salt, token de sessao so como hash,
cookie HttpOnly, expiracao/revogacao, sessao so autoriza a
propria conta (aprendizado isolado e /api/v1/ask), cadastro
fechado por padrao, legado do #368 intacto e configuracao
malformada falhando fechado.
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
from src.api.dependencies import (  # noqa: E402
    get_client_learning_store,
    get_execution_service,
    get_user_auth_store,
)
from src.api.routes_user_auth import reset_login_attempts  # noqa: E402
from src.client_learning.store import ClientLearningStore  # noqa: E402
from src.user_auth.store import UserAuthStore  # noqa: E402
from tests.test_client_learning.test_ask_wiring import (  # noqa: E402
    FakeExecutionService,
)

KEYS = {"conta-a": "key-a", "conta-b": "key-b"}
PASSWORD = "senha-forte-123"
ENV_KEYS = (
    "LLM_API_KEY", "LLM_API_KEY_READONLY", "LLM_ACCOUNT_API_KEYS",
    "LLM_USER_AUTH_DIR", "LLM_USER_AUTH_PBKDF2_ITERATIONS",
    "LLM_SESSION_TTL_SECONDS", "LLM_ALLOW_OPEN_REGISTRATION",
    "LLM_SESSION_COOKIE_SECURE",
    "LLM_API_KEY_RATE_LIMIT_PER_MINUTE",
)


class TestUserAuth(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._env = {k: os.environ.get(k) for k in ENV_KEYS}
        os.environ["LLM_API_KEY"] = "test-full-key"
        os.environ["LLM_API_KEY_READONLY"] = "test-read-key"
        os.environ["LLM_ACCOUNT_API_KEYS"] = json.dumps(KEYS)
        os.environ["LLM_USER_AUTH_DIR"] = self.tmp.name
        os.environ["LLM_USER_AUTH_PBKDF2_ITERATIONS"] = "1000"
        os.environ.pop("LLM_ALLOW_OPEN_REGISTRATION", None)
        os.environ.pop("LLM_SESSION_COOKIE_SECURE", None)
        os.environ.pop("LLM_SESSION_TTL_SECONDS", None)
        os.environ.pop("LLM_API_KEY_RATE_LIMIT_PER_MINUTE", None)
        self._overrides = dict(app.dependency_overrides)
        app.dependency_overrides.clear()
        self.auth_store = UserAuthStore(root=self.tmp.name)
        self.learning = ClientLearningStore(root=self.tmp.name + "-cl")
        self.learning.set_consent("conta-a", "corporate", True)
        self.learning.teach("conta-a", "corporate", "synonym",
                            "lt", "leite")
        app.dependency_overrides[get_user_auth_store] = (
            lambda: self.auth_store)
        app.dependency_overrides[get_client_learning_store] = (
            lambda: self.learning)
        app.dependency_overrides[get_execution_service] = (
            lambda: FakeExecutionService())
        reset_login_attempts()
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self._overrides)
        for key, value in self._env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.tmp.cleanup()

    def _register(self, key="key-a", account="conta-a",
                  email="ana@empresa.example", password=PASSWORD):
        headers = {"X-API-Key": key} if key else {}
        return self.client.post(
            "/api/v1/auth/register",
            json={"account": account, "email": email,
                  "password": password},
            headers=headers)

    def _login(self, email="ana@empresa.example", password=PASSWORD):
        return self.client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password})

    def test_cadastro_exige_chave_da_propria_conta(self):
        self.assertEqual(self._register(key=None).status_code, 403)
        self.assertEqual(
            self._register(key="test-full-key").status_code, 403)
        self.assertEqual(self._register(key="key-b").status_code, 403)
        created = self._register()
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json()["account"], "conta-a")
        self.assertNotIn(PASSWORD, created.text)
        self.assertNotIn("password", created.text)

    def test_cadastro_duplicado_e_validacao_genericos(self):
        self.assertEqual(self._register().status_code, 201)
        duplicate = self._register()
        self.assertEqual(duplicate.status_code, 409)
        self.assertNotIn("ana@empresa.example", duplicate.text)
        short = self._register(email="bia@empresa.example",
                               password="curta")
        self.assertEqual(short.status_code, 422)
        bad_email = self._register(email="sem-arroba")
        self.assertEqual(bad_email.status_code, 422)

    def test_senha_e_token_nunca_em_texto_puro_no_arquivo(self):
        self._register()
        login = self._login()
        self.assertEqual(login.status_code, 200)
        token = login.cookies.get("pa_session")
        self.assertTrue(token)
        raw = open(os.path.join(self.tmp.name, "users.json"),
                   encoding="utf-8").read()
        self.assertNotIn(PASSWORD, raw)
        self.assertNotIn(token, raw)
        self.assertNotIn(PASSWORD, login.text)
        self.assertNotIn(token, login.text)
        self.assertIn("httponly", login.headers["set-cookie"].lower())
        self.assertIn("samesite=lax",
                      login.headers["set-cookie"].lower())

    def test_login_senha_errada_e_email_inexistente_iguais(self):
        self._register()
        wrong = self._login(password="senha-errada-123")
        missing = self._login(email="ninguem@empresa.example")
        self.assertEqual(wrong.status_code, 401)
        self.assertEqual(missing.status_code, 401)
        self.assertEqual(wrong.json(), missing.json())

    def test_me_logout_e_revogacao(self):
        self._register()
        login = self._login()
        token = login.cookies.get("pa_session")
        me = self.client.get("/api/v1/auth/me")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["account"], "conta-a")
        out = self.client.post("/api/v1/auth/logout")
        self.assertEqual(out.status_code, 200)
        self.assertTrue(out.json()["revoked"])
        replay = TestClient(app).get(
            "/api/v1/auth/me",
            headers={"X-Session-Token": token})
        self.assertEqual(replay.status_code, 401)

    def test_sessao_expirada_nao_autoriza(self):
        self._register()
        login = self._login()
        token = login.cookies.get("pa_session")
        path = os.path.join(self.tmp.name, "users.json")
        data = json.load(open(path, encoding="utf-8"))
        data["sessions"][0]["expires_at"] = int(time.time()) - 1
        json.dump(data, open(path, "w", encoding="utf-8"))
        expired = TestClient(app).get(
            "/api/v1/auth/me", headers={"X-Session-Token": token})
        self.assertEqual(expired.status_code, 401)

    def test_sessao_acessa_propria_conta_e_nao_cruza(self):
        self._register()
        self._login()
        own = self.client.get(
            "/api/v1/client-learning/conta-a/corporate/profile",
            headers={"X-Account-Id": "conta-a"})
        self.assertEqual(own.status_code, 200)
        cross = self.client.get(
            "/api/v1/client-learning/conta-b/corporate/profile",
            headers={"X-Account-Id": "conta-b"})
        self.assertEqual(cross.status_code, 403)

    def test_sessao_no_ask_propria_conta_e_cruzamento_403(self):
        self._register()
        self._login()
        body = {"query": "quanto vendeu de LT?"}
        own = self.client.post(
            "/api/v1/ask", json=body,
            headers={"X-Account-Id": "conta-a",
                     "X-Client-Context": "corporate"})
        self.assertEqual(own.status_code, 200)
        cross = self.client.post(
            "/api/v1/ask", json=body,
            headers={"X-Account-Id": "conta-b",
                     "X-Client-Context": "corporate"})
        self.assertEqual(cross.status_code, 403)

    def test_chave_da_conta_continua_valendo_sem_sessao(self):
        fresh = TestClient(app)
        ok = fresh.get(
            "/api/v1/client-learning/conta-a/corporate/profile",
            headers={"X-API-Key": "key-a", "X-Account-Id": "conta-a"})
        self.assertEqual(ok.status_code, 200)
        denied = fresh.get(
            "/api/v1/client-learning/conta-a/corporate/profile",
            headers={"X-API-Key": "test-full-key",
                     "X-Account-Id": "conta-a"})
        self.assertEqual(denied.status_code, 403)

    def test_legado_sem_chaves_por_conta(self):
        os.environ.pop("LLM_ACCOUNT_API_KEYS", None)
        # Cadastro vira operacao do operador (chave global execute).
        self.assertEqual(
            self._register(key="test-read-key").status_code, 403)
        self.assertEqual(
            self._register(key="test-full-key").status_code, 201)
        self._login()
        own = self.client.get(
            "/api/v1/client-learning/conta-a/corporate/profile",
            headers={"X-Account-Id": "conta-a"})
        self.assertEqual(own.status_code, 200)

    def test_cadastro_aberto_so_com_opt_in_explicito(self):
        os.environ["LLM_ALLOW_OPEN_REGISTRATION"] = "1"
        # Cadastro aberto exige cadastro completo + termos.
        self.assertEqual(self._register(key=None).status_code, 422)
        created = self.client.post(
            "/api/v1/auth/register",
            json={"account": "conta-a", "email": "ana@empresa.example",
                  "password": PASSWORD,
                  "password_confirmation": PASSWORD,
                  "name": "Ana Sintetica", "company": "Empresa Exemplo",
                  "account_type": "empresa", "terms_accepted": True,
                  "terms_version": "2026-12-21.1"})
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json()["demo"]["days"], 15)

    def test_config_malformada_falha_fechado(self):
        os.environ["LLM_ALLOW_OPEN_REGISTRATION"] = "talvez"
        self.assertEqual(self._register().status_code, 503)
        os.environ.pop("LLM_ALLOW_OPEN_REGISTRATION", None)
        os.environ["LLM_SESSION_TTL_SECONDS"] = "abc"
        self._register()
        self.assertEqual(self._login().status_code, 503)

    def test_armazenamento_corrompido_falha_fechado(self):
        with open(os.path.join(self.tmp.name, "users.json"), "w",
                  encoding="utf-8") as fh:
            fh.write("{corrompido")
        self.assertEqual(self._login().status_code, 503)

    def test_me_sem_sessao_401(self):
        self.assertEqual(
            TestClient(app).get("/api/v1/auth/me").status_code, 401)


if __name__ == "__main__":
    unittest.main()
