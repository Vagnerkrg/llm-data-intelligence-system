"""Gaps #346: telas do app ligadas a auth, upload e pergunta.

Dados 100% sinteticos. Upload CSV/XLSX entra somente na base da
conta da sessao/contexto; pergunta responde com fontes dessa base.
"""
import io
import json
import os
import tempfile
import unittest
import zipfile

os.environ.setdefault("LLM_API_KEY", "test-full-key")
os.environ.setdefault("LLM_API_KEY_READONLY", "test-read-key")

from fastapi.testclient import TestClient  # noqa: E402

from src.api.app import app  # noqa: E402
from src.api.dependencies import (  # noqa: E402
    get_app_dataset_store,
    get_client_learning_store,
    get_user_auth_store,
)
from src.api.routes_user_auth import reset_login_attempts  # noqa: E402
from src.app_datasets.store import AppDatasetStore, parse_upload  # noqa: E402
from src.client_learning.store import ClientLearningStore  # noqa: E402
from src.user_auth.store import UserAuthStore  # noqa: E402

KEYS = {"conta-a": "key-a", "conta-b": "key-b"}
PASSWORD = "senha-sintetica-123"
CSV = ("categoria;valor\n"
       "alimentos;10,50\n"
       "alimentos;20,00\n"
       "bebidas;5,50\n").encode("utf-8")
ENV_KEYS = (
    "LLM_API_KEY", "LLM_API_KEY_READONLY", "LLM_ACCOUNT_API_KEYS",
    "LLM_USER_AUTH_DIR", "LLM_USER_AUTH_PBKDF2_ITERATIONS",
    "LLM_ALLOW_OPEN_REGISTRATION",
)


def _xlsx() -> bytes:
    sheet = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/'
        'spreadsheetml/2006/main"><sheetData>'
        '<row r="1"><c r="A1" t="inlineStr"><is><t>produto</t></is></c>'
        '<c r="B1" t="inlineStr"><is><t>preco</t></is></c></row>'
        '<row r="2"><c r="A2" t="inlineStr"><is><t>cafe</t></is></c>'
        '<c r="B2"><v>10</v></c></row>'
        '<row r="3"><c r="A3" t="inlineStr"><is><t>cha</t></is></c>'
        '<c r="B3"><v>20</v></c></row>'
        "</sheetData></worksheet>")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("xl/workbook.xml", "<workbook/>")
        archive.writestr("xl/worksheets/sheet1.xml", sheet)
    return buf.getvalue()


class TestAppFlow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._env = {k: os.environ.get(k) for k in ENV_KEYS}
        os.environ["LLM_API_KEY"] = "test-full-key"
        os.environ["LLM_API_KEY_READONLY"] = "test-read-key"
        os.environ["LLM_ACCOUNT_API_KEYS"] = json.dumps(KEYS)
        os.environ["LLM_USER_AUTH_DIR"] = self.tmp.name
        os.environ["LLM_USER_AUTH_PBKDF2_ITERATIONS"] = "1000"
        os.environ.pop("LLM_ALLOW_OPEN_REGISTRATION", None)
        self._overrides = dict(app.dependency_overrides)
        app.dependency_overrides.clear()
        self.auth = UserAuthStore(root=self.tmp.name)
        self.datasets = AppDatasetStore(root=self.tmp.name + "-ds")
        self.learning = ClientLearningStore(root=self.tmp.name + "-cl")
        app.dependency_overrides[get_user_auth_store] = lambda: self.auth
        app.dependency_overrides[get_app_dataset_store] = (
            lambda: self.datasets)
        app.dependency_overrides[get_client_learning_store] = (
            lambda: self.learning)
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

    def _conta(self, account="conta-a", email="ana@empresa.example"):
        created = self.client.post(
            "/api/v1/auth/register",
            json={"account": account, "email": email,
                  "password": PASSWORD},
            headers={"X-API-Key": KEYS[account]})
        self.assertEqual(created.status_code, 201)
        logged = self.client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": PASSWORD})
        self.assertEqual(logged.status_code, 200)
        return logged

    def _upload(self, raw=CSV, name="vendas.csv", context="personal",
                learn=0):
        return self.client.post(
            f"/api/v1/app/datasets?context={context}&learn={learn}",
            content=raw,
            headers={"X-Filename": name,
                     "Content-Type": "application/octet-stream"})

    def _ask(self, question, context="personal"):
        return self.client.post(
            "/api/v1/app/ask",
            json={"question": question, "context": context})

    def test_tela_do_app_servida_sem_armazenamento_inseguro(self):
        page = self.client.get("/app/pergunta.html")
        self.assertEqual(page.status_code, 200)
        for trecho in ("form-entrar", "form-cadastrar", "form-recuperar",
                       "form-verificar", "form-upload", "form-pergunta"):
            self.assertIn(trecho, page.text)
        script = self.client.get("/app/pergunta.js")
        self.assertEqual(script.status_code, 200)
        self.assertNotIn("localStorage", script.text)
        self.assertNotIn("sessionStorage", script.text)
        self.assertIn("/api/v1/app/ask", script.text)

    def test_upload_e_pergunta_exigem_sessao(self):
        self.assertEqual(self._upload().status_code, 401)
        self.assertEqual(self._ask("total de valor").status_code, 401)
        self.assertEqual(
            self.client.get("/api/v1/app/datasets").status_code, 401)

    def test_csv_upload_e_pergunta_com_fontes(self):
        self._conta()
        sent = self._upload()
        self.assertEqual(sent.status_code, 201)
        self.assertEqual(sent.json()["rows_kept"], 3)
        total = self._ask("Qual o total de valor?")
        self.assertEqual(total.status_code, 200)
        self.assertIn("36", total.json()["answer"])
        self.assertEqual(total.json()["sources"][0]["source"], "vendas.csv")
        grouped = self._ask("Total de valor por categoria")
        self.assertIn("alimentos: 30,50", grouped.json()["answer"])
        self.assertIn("bebidas: 5,50", grouped.json()["answer"])

    def test_xlsx_aba_principal_upload_e_media(self):
        self._conta()
        sent = self._upload(_xlsx(), "precos.xlsx")
        self.assertEqual(sent.status_code, 201)
        answer = self._ask("Qual a media de preco?")
        self.assertEqual(answer.status_code, 200)
        self.assertIn("15", answer.json()["answer"])
        self.assertEqual(answer.json()["sources"][0]["source"],
                         "precos.xlsx")

    def test_arquivo_invalido_erro_claro(self):
        self._conta()
        self.assertEqual(
            self._upload(b"texto", "nota.txt").status_code, 422)
        self.assertEqual(self._upload(b"", "vazia.csv").status_code, 422)
        self.assertEqual(
            self._upload(b"nao-e-zip", "quebrado.xlsx").status_code, 422)
        self.assertEqual(
            self._upload(b"a;b\n", "sem-linhas.csv").status_code, 422)

    def test_isolamento_entre_contas(self):
        self._conta()
        dataset_id = self._upload().json()["id"]
        self.client.post("/api/v1/auth/logout", json={})
        self._conta("conta-b", "bia@empresa.example")
        listed = self.client.get("/api/v1/app/datasets")
        self.assertEqual(listed.json()["datasets"], [])
        self.assertEqual(self._ask("total de valor").status_code, 404)
        deleted = self.client.delete(
            f"/api/v1/app/datasets/{dataset_id}")
        self.assertEqual(deleted.status_code, 404)

    def test_isolamento_entre_contextos(self):
        self._conta()
        self.assertEqual(
            self._upload(context="corporate").status_code, 201)
        self.assertEqual(
            self._ask("total de valor", "personal").status_code, 404)
        self.assertEqual(
            self._ask("total de valor", "corporate").status_code, 200)

    def test_aprendizado_somente_com_opt_in(self):
        self._conta()
        sent = self._upload(learn=0)
        self.assertFalse(sent.json()["learned"])
        profile = self.learning.profile("conta-a", "personal")
        self.assertEqual(profile["spreadsheets"], {})
        sent = self._upload(learn=1)
        self.assertTrue(sent.json()["learned"])
        profile = self.learning.profile("conta-a", "personal")
        self.assertIn("vendas.csv", profile["spreadsheets"])

    def test_excluir_dataset_e_pergunta_sem_base(self):
        self._conta()
        dataset_id = self._upload().json()["id"]
        deleted = self.client.delete(
            f"/api/v1/app/datasets/{dataset_id}")
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(self._ask("total de valor").status_code, 404)

    def test_contexto_invalido_falha_fechado(self):
        self._conta()
        self.assertEqual(
            self._upload(context="outro").status_code, 422)
        self.assertEqual(
            self._ask("total", "outro").status_code, 422)

    def test_limite_de_tamanho_no_parser(self):
        with self.assertRaises(ValueError):
            parse_upload("grande.csv", b"a\n" + b"1\n" * 16_000_000)

    def test_logout_revoga_acesso_ao_fluxo(self):
        self._conta()
        self.assertEqual(self._upload().status_code, 201)
        self.assertEqual(
            self.client.post("/api/v1/auth/logout", json={}).status_code,
            200)
        self.assertEqual(self.client.get("/api/v1/auth/me").status_code,
                         401)
        self.assertEqual(self._ask("total de valor").status_code, 401)


if __name__ == "__main__":
    unittest.main()
