"""Gaps #346: autenticacao por conta.

Com LLM_ACCOUNT_API_KEYS configurado, cada conta so acessa a propria
base isolada com a propria chave: chave global, readonly e de outra
conta sao negadas (403). Sem a variavel, modo legado intacto.
Configuracao malformada falha fechado (503).
"""
import json
import os
import tempfile
import unittest

os.environ.setdefault("LLM_API_KEY", "test-full-key")
os.environ.setdefault("LLM_API_KEY_READONLY", "test-read-key")

from fastapi.testclient import TestClient  # noqa: E402

from src.api.app import app  # noqa: E402
from src.api.dependencies import (  # noqa: E402
    get_client_learning_store,
    get_execution_service,
)
from tests.test_client_learning.test_ask_wiring import (  # noqa: E402
    FakeExecutionService,
)
from src.client_learning.store import ClientLearningStore  # noqa: E402

KEYS = {"conta-a": "key-a", "conta-b": "key-b"}


class TestAccountAuth(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._env = {k: os.environ.get(k) for k in (
            "LLM_API_KEY", "LLM_API_KEY_READONLY",
            "LLM_ACCOUNT_API_KEYS")}
        os.environ["LLM_API_KEY"] = "test-full-key"
        os.environ["LLM_API_KEY_READONLY"] = "test-read-key"
        os.environ["LLM_ACCOUNT_API_KEYS"] = json.dumps(KEYS)
        self._overrides = dict(app.dependency_overrides)
        app.dependency_overrides.clear()
        self.store = ClientLearningStore(root=self.tmp.name)
        self.store.set_consent("conta-a", "corporate", True)
        self.store.teach("conta-a", "corporate", "synonym",
                         "lt", "leite")
        app.dependency_overrides[get_client_learning_store] = (
            lambda: self.store)
        app.dependency_overrides[get_execution_service] = (
            lambda: FakeExecutionService())
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self._overrides)
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def _profile(self, key):
        return self.client.get(
            "/api/v1/client-learning/conta-a/corporate/profile",
            headers={"X-API-Key": key, "X-Account-Id": "conta-a"})

    def test_propria_chave_acessa(self):
        self.assertEqual(self._profile("key-a").status_code, 200)

    def test_global_e_outra_conta_negadas(self):
        for key in ("test-full-key", "test-read-key", "key-b"):
            self.assertEqual(self._profile(key).status_code, 403, key)

    def test_ask_exige_chave_da_conta(self):
        body = {"query": "quanto vendeu de LT?"}
        headers = {"X-Account-Id": "conta-a",
                   "X-Client-Context": "corporate"}
        ok = self.client.post(
            "/api/v1/ask", json=body,
            headers={**headers, "X-API-Key": "key-a"})
        self.assertEqual(ok.status_code, 200)
        for key in ("test-full-key", "key-b"):
            denied = self.client.post(
                "/api/v1/ask", json=body,
                headers={**headers, "X-API-Key": key})
            self.assertEqual(denied.status_code, 403, key)

    def test_sem_config_modo_legado(self):
        os.environ.pop("LLM_ACCOUNT_API_KEYS", None)
        self.assertEqual(
            self._profile("test-full-key").status_code, 200)

    def test_config_malformada_falha_fechado(self):
        os.environ["LLM_ACCOUNT_API_KEYS"] = "nao-e-json"
        self.assertEqual(self._profile("key-a").status_code, 503)


if __name__ == "__main__":
    unittest.main()
