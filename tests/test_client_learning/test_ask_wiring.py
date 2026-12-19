"""Gaps #346: aprendizado isolado ligado ao POST /api/v1/ask.

Com X-Account-Id + X-Client-Context, a pergunta e enriquecida so
com a base daquela conta/contexto (com consentimento) e registrada
como frequente. Sem cabecalhos, comportamento anterior intacto.
"""
import os
import tempfile
import unittest
from datetime import datetime, timezone

os.environ.setdefault("LLM_API_KEY", "test-full-key")
os.environ.setdefault("LLM_API_KEY_READONLY", "test-read-key")

from fastapi.testclient import TestClient  # noqa: E402

from src.api.app import app  # noqa: E402
from src.api.dependencies import (  # noqa: E402
    get_client_learning_store,
    get_execution_service,
)
from src.api.schemas import (  # noqa: E402
    ExecutionMetadata,
    ExecutionResponse,
    ExecutionResult,
    ExecutionStatus,
)
from src.client_learning.store import ClientLearningStore  # noqa: E402

FULL = {"X-API-Key": "test-full-key"}


class FakeExecutionService:
    def __init__(self):
        self.queries = []

    def execute(self, request):
        self.queries.append(request.query)
        now = datetime.now(timezone.utc)
        return ExecutionResponse(
            execution_id="exec-346",
            status=ExecutionStatus.COMPLETED,
            created_at=now,
            started_at=now,
            finished_at=now,
            duration_ms=1.0,
            metadata=ExecutionMetadata(source="api", values={}),
            result=ExecutionResult(answer="ok"),
        )


class TestEnrichQuestion(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ClientLearningStore(root=self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _teach_a(self):
        self.store.set_consent("conta-a", "corporate", True)
        self.store.teach("conta-a", "corporate", "synonym",
                         "lt", "leite")
        self.store.teach("conta-a", "corporate", "code",
                         "SKU9", "produto nove")
        self.store.teach("conta-a", "corporate", "column",
                         "vlr", "valor em reais")

    def test_enriquece_so_com_base_da_conta_e_contexto(self):
        self._teach_a()
        out = self.store.enrich_question(
            "conta-a", "corporate", "quanto vendeu de LT e SKU9 no vlr?")
        self.assertIn("lt = leite", out["question"])
        self.assertIn("sku9 = produto nove", out["question"])
        self.assertIn("vlr = valor em reais", out["question"])
        self.assertEqual(len(out["applied"]), 3)
        # Outra conta e outro contexto: nada vaza.
        for account, context in (("conta-b", "corporate"),
                                 ("conta-a", "personal")):
            other = self.store.enrich_question(
                account, context, "quanto vendeu de LT?")
            self.assertEqual(other["applied"], [])
            self.assertEqual(other["question"],
                             "quanto vendeu de LT?")

    def test_sem_consentimento_nao_enriquece(self):
        self._teach_a()
        self.store.set_consent("conta-a", "corporate", False)
        out = self.store.enrich_question(
            "conta-a", "corporate", "quanto vendeu de LT?")
        self.assertFalse(out["consent"])
        self.assertEqual(out["question"], "quanto vendeu de LT?")

    def test_significado_ja_escrito_nao_duplica(self):
        self._teach_a()
        out = self.store.enrich_question(
            "conta-a", "corporate", "quanto vendeu de leite (LT)?")
        self.assertEqual(out["applied"], [])


class TestAskWiring(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._env = {k: os.environ.get(k) for k in
                     ("LLM_API_KEY", "LLM_API_KEY_READONLY")}
        os.environ["LLM_API_KEY"] = "test-full-key"
        os.environ["LLM_API_KEY_READONLY"] = "test-read-key"
        self._overrides = dict(app.dependency_overrides)
        app.dependency_overrides.clear()
        self.store = ClientLearningStore(root=self.tmp.name)
        self.service = FakeExecutionService()
        app.dependency_overrides[get_client_learning_store] = (
            lambda: self.store)
        app.dependency_overrides[get_execution_service] = (
            lambda: self.service)
        self.client = TestClient(app)
        self.store.set_consent("conta-a", "corporate", True)
        self.store.teach("conta-a", "corporate", "synonym",
                         "lt", "leite")

    def tearDown(self):
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self._overrides)
        for key, value in self._env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.tmp.cleanup()

    def test_ask_com_conta_enriquece_e_registra(self):
        r = self.client.post(
            "/api/v1/ask", json={"query": "quanto vendeu de LT?"},
            headers={**FULL, "X-Account-Id": "conta-a",
                     "X-Client-Context": "corporate"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("lt = leite", self.service.queries[-1])
        meta = r.json()["metadata"]["values"]["client_learning"]
        self.assertTrue(meta["consent"])
        self.assertTrue(meta["recorded"])
        self.assertEqual(meta["applied"][0]["value"], "leite")
        profile = self.store.profile("conta-a", "corporate")
        self.assertEqual(
            profile["frequent_questions"][0]["count"], 1)

    def test_ask_sem_cabecalhos_comportamento_anterior(self):
        r = self.client.post(
            "/api/v1/ask", json={"query": "quanto vendeu de LT?"},
            headers=FULL)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.service.queries[-1],
                         "quanto vendeu de LT?")
        self.assertNotIn(
            "client_learning", r.json()["metadata"]["values"])

    def test_cabecalho_solto_ou_contexto_invalido_falha_fechado(self):
        r = self.client.post(
            "/api/v1/ask", json={"query": "oi"},
            headers={**FULL, "X-Account-Id": "conta-a"})
        self.assertEqual(r.status_code, 422)
        r = self.client.post(
            "/api/v1/ask", json={"query": "oi"},
            headers={**FULL, "X-Account-Id": "conta-a",
                     "X-Client-Context": "empresa"})
        self.assertEqual(r.status_code, 422)


if __name__ == "__main__":
    unittest.main()
