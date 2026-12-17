import os
import tempfile
import unittest

os.environ.setdefault("LLM_API_KEY", "test-full-key")
os.environ.setdefault("LLM_API_KEY_READONLY", "test-read-key")

from fastapi.testclient import TestClient  # noqa: E402

from src.api.app import app  # noqa: E402
from src.api.dependencies import get_client_learning_store  # noqa: E402
from src.client_learning.store import ClientLearningStore  # noqa: E402

FULL = {"X-API-Key": "test-full-key"}
READ = {"X-API-Key": "test-read-key"}


class TestClientLearningApiAndScreens(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._env = {k: os.environ.get(k) for k in
                     ("LLM_API_KEY", "LLM_API_KEY_READONLY")}
        os.environ["LLM_API_KEY"] = "test-full-key"
        os.environ["LLM_API_KEY_READONLY"] = "test-read-key"
        # Outros modulos vazam dependency_overrides no app global;
        # isola este teste e restaura o estado anterior no fim.
        self._overrides = dict(app.dependency_overrides)
        app.dependency_overrides.clear()
        store = ClientLearningStore(root=self.tmp.name)
        app.dependency_overrides[get_client_learning_store] = (
            lambda: store)
        self.client = TestClient(app)
        self.base = "/api/v1/client-learning/conta-a/corporate"
        self.hdr = {**FULL, "X-Account-Id": "conta-a"}

    def tearDown(self):
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self._overrides)
        for key, value in self._env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.tmp.cleanup()

    def test_fluxo_completo_e_cruzamento_bloqueado(self):
        r = self.client.post(
            f"{self.base}/consent", json={"enabled": True},
            headers=self.hdr)
        self.assertEqual(r.status_code, 200, r.text)
        r = self.client.post(
            f"{self.base}/spreadsheets",
            json={"source": "vendas.csv",
                  "rows": [{"produto": "LT", "valor": "10,50"}],
                  "category_map": {"LT": "leite"}},
            headers=self.hdr)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["learned"])
        # Outra conta com a mesma chave global: header divergente = 403.
        r = self.client.get(
            f"{self.base}/profile",
            headers={**FULL, "X-Account-Id": "conta-b"})
        self.assertEqual(r.status_code, 403)
        # Sem header de conta tambem falha fechado.
        r = self.client.get(f"{self.base}/profile", headers=FULL)
        self.assertEqual(r.status_code, 403)
        # Read-only le, mas nao muta.
        r = self.client.get(
            f"{self.base}/resolve", params={"term": "lt"},
            headers={**READ, "X-Account-Id": "conta-a"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["value"], "leite")
        r = self.client.post(
            f"{self.base}/teach",
            json={"kind": "code", "key": "X", "value": "y"},
            headers={**READ, "X-Account-Id": "conta-a"})
        self.assertEqual(r.status_code, 403)

    def test_telas_e_branding_servidos(self):
        r = self.client.get("/app/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Pergunta aí", r.text)
        self.assertIn("/assets/branding/app/favicon-32.png", r.text)
        r = self.client.get("/app/app.js")
        self.assertEqual(r.status_code, 200)
        # Fora de frontend/ nao serve.
        r = self.client.get("/app/../src/api/app.py")
        self.assertIn(r.status_code, (404, 405))
        r = self.client.get("/assets/branding/app/pwa-192.png")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["content-type"], "image/png")
        self.assertTrue(r.content.startswith(b"\x89PNG"))
        r = self.client.get("/assets/branding/app/nao-existe.png")
        self.assertEqual(r.status_code, 404)


if __name__ == "__main__":
    unittest.main()
