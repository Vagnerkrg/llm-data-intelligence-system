"""Gaps #346: cadastro completo e demonstracao de 15 dias.

Decisao do dono em 2026-12-21: 15 dias, 3 uploads, 30 perguntas,
30 MB por arquivo (PC e celular), 1 acesso e 1 celular pareado.
Dados 100% sinteticos; nenhum dado real, segredo ou gateway.
"""
import hashlib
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
    get_app_dataset_store,
    get_client_learning_store,
    get_companion_store,
    get_user_auth_store,
)
from src.api.routes_companion import reset_companion_attempts  # noqa: E402
from src.api.routes_user_auth import reset_login_attempts  # noqa: E402
from src.app_datasets.store import (  # noqa: E402
    MAX_COLUMNS,
    MAX_ROWS,
    MAX_UPLOAD_BYTES,
    AppDatasetStore,
    parse_upload,
)
from src.client_learning.store import ClientLearningStore  # noqa: E402
from src.companion.store import CompanionStore  # noqa: E402
from src.user_auth.store import (  # noqa: E402
    DEMO_DAYS,
    DEMO_QUESTION_LIMIT,
    DEMO_UPLOAD_LIMIT,
    TERMS_VERSION,
    UserAuthStore,
)

PASSWORD = "senha-sintetica-123"
CSV = b"categoria;valor\nalimentos;10\nbebidas;5\n"
ENV_KEYS = (
    "LLM_API_KEY", "LLM_API_KEY_READONLY", "LLM_ACCOUNT_API_KEYS",
    "LLM_USER_AUTH_DIR", "LLM_USER_AUTH_PBKDF2_ITERATIONS",
    "LLM_ALLOW_OPEN_REGISTRATION",
)


def _body(account="demo-a", email="ana@exemplo.example",
          account_type="empresa", company="Empresa Exemplo",
          terms=True, confirmation=PASSWORD, name="Ana Sintetica"):
    return {
        "account": account, "email": email, "password": PASSWORD,
        "password_confirmation": confirmation, "name": name,
        "company": company, "account_type": account_type,
        "terms_accepted": terms,
        "terms_version": TERMS_VERSION,
    }


class TestDemoCadastro(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._env = {k: os.environ.get(k) for k in ENV_KEYS}
        os.environ["LLM_API_KEY"] = "test-full-key"
        os.environ["LLM_API_KEY_READONLY"] = "test-read-key"
        os.environ.pop("LLM_ACCOUNT_API_KEYS", None)
        os.environ["LLM_USER_AUTH_DIR"] = self.tmp.name
        os.environ["LLM_USER_AUTH_PBKDF2_ITERATIONS"] = "1000"
        os.environ["LLM_ALLOW_OPEN_REGISTRATION"] = "1"
        self._overrides = dict(app.dependency_overrides)
        app.dependency_overrides.clear()
        self.auth = UserAuthStore(root=self.tmp.name)
        self.datasets = AppDatasetStore(root=self.tmp.name + "-ds")
        self.learning = ClientLearningStore(root=self.tmp.name + "-cl")
        self.companion = CompanionStore(
            directory=self.tmp.name + "-companion")
        app.dependency_overrides[get_user_auth_store] = lambda: self.auth
        app.dependency_overrides[get_app_dataset_store] = (
            lambda: self.datasets)
        app.dependency_overrides[get_client_learning_store] = (
            lambda: self.learning)
        app.dependency_overrides[get_companion_store] = (
            lambda: self.companion)
        reset_login_attempts()
        reset_companion_attempts()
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

    def _register(self, **kw):
        return self.client.post("/api/v1/auth/register", json=_body(**kw))

    def _login(self, email="ana@exemplo.example"):
        return self.client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": PASSWORD})

    def _conta_demo(self, **kw):
        created = self._register(**kw)
        self.assertEqual(created.status_code, 201, created.text)
        self.assertEqual(
            self._login(kw.get("email", "ana@exemplo.example"))
            .status_code, 200)
        return created

    def _upload(self, raw=CSV, name="vendas.csv"):
        return self.client.post(
            "/api/v1/app/datasets?context=personal",
            content=raw,
            headers={"X-Filename": name,
                     "Content-Type": "application/octet-stream"})

    def _ask(self):
        return self.client.post(
            "/api/v1/app/ask",
            json={"question": "Qual o total de valor?",
                  "context": "personal"})

    def _demo(self):
        return self.client.get("/api/v1/auth/demo").json()["demo"]

    def _expire(self, account="demo-a"):
        path = os.path.join(self.tmp.name, "users.json")
        data = json.load(open(path, encoding="utf-8"))
        expires = int(time.time()) - 1
        data["demos"][account]["expires_at"] = expires
        data["demos"][account]["started_at"] = expires - 15 * 24 * 3600
        json.dump(data, open(path, "w", encoding="utf-8"))

    # -- cadastro completo ------------------------------------------
    def test_cadastro_empresa_inicia_demo_15_dias(self):
        created = self._conta_demo()
        demo = created.json()["demo"]
        self.assertEqual(demo["days"], 15)
        self.assertEqual(DEMO_DAYS, 15)
        self.assertEqual(
            demo["expires_at"] - demo["started_at"], 15 * 24 * 3600)
        self.assertEqual(demo["uploads_remaining"], 3)
        self.assertEqual(demo["questions_remaining"], 30)
        self.assertEqual(demo["max_file_bytes"], 30 * 1024 * 1024)
        me = self.client.get("/api/v1/auth/me").json()
        self.assertEqual(me["name"], "Ana Sintetica")
        self.assertEqual(me["company"], "Empresa Exemplo")
        self.assertEqual(me["account_type"], "company")
        self.assertNotIn(PASSWORD, created.text)

    def test_cadastro_pessoal_empresa_opcional(self):
        created = self._register(account_type="pessoal", company="")
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json()["account_type"], "personal")

    def test_cadastro_empresa_sem_empresa_recusado(self):
        self.assertEqual(
            self._register(company="").status_code, 422)

    def test_cadastro_sem_termos_recusado(self):
        self.assertEqual(self._register(terms=False).status_code, 422)

    def test_cadastro_confirmacao_divergente_recusado(self):
        self.assertEqual(
            self._register(confirmation="outra-senha-123").status_code,
            422)

    def test_cadastro_sem_nome_ou_tipo_invalido_recusado(self):
        self.assertEqual(self._register(name="").status_code, 422)
        self.assertEqual(
            self._register(account_type="outro").status_code, 422)

    def test_cadastro_aberto_nao_reivindica_conta_existente(self):
        self._register()
        other = self._register(email="bia@exemplo.example")
        self.assertIn(other.status_code, (403, 409))

    def test_demo_um_acesso_segundo_usuario_recusado(self):
        self._conta_demo()
        # Mesmo com sessao da conta, demonstracao e de 1 acesso.
        second = self._register(email="bia@exemplo.example")
        self.assertEqual(second.status_code, 403)
        self.assertEqual(
            second.json()["error"]["code"], "DEMO_ACCESS_LIMIT")

    def test_legado_grandfathered_sem_demo(self):
        os.environ.pop("LLM_ALLOW_OPEN_REGISTRATION", None)
        created = self.client.post(
            "/api/v1/auth/register",
            json={"account": "legado-a",
                  "email": "legado@exemplo.example",
                  "password": PASSWORD},
            headers={"X-API-Key": "test-full-key"})
        self.assertEqual(created.status_code, 201)
        self.assertIsNone(created.json()["demo"])
        self._login("legado@exemplo.example")
        self.assertIsNone(self._demo())
        for _ in range(DEMO_UPLOAD_LIMIT + 1):
            self.assertEqual(self._upload().status_code, 201)

    # -- limites ------------------------------------------------------
    def test_tres_uploads_e_quarto_recusado_sem_consumir(self):
        self._conta_demo()
        # Upload invalido nao consome credito.
        self.assertEqual(
            self._upload(b"texto", "nota.txt").status_code, 422)
        self.assertEqual(self._demo()["uploads_used"], 0)
        for i in range(3):
            sent = self._upload(
                f"categoria;valor\na;{i + 1}\n".encode(),
                f"vendas-{i}.csv")
            self.assertEqual(sent.status_code, 201)
        self.assertEqual(self._demo()["uploads_remaining"], 0)
        refused = self._upload(b"categoria;valor\na;9\n", "extra.csv")
        self.assertEqual(refused.status_code, 403)
        self.assertIn("3 uploads", refused.json()["error"]["message"])
        self.assertEqual(self._demo()["uploads_used"], 3)

    def test_excluir_nao_devolve_credito_de_upload(self):
        self._conta_demo()
        dataset_id = self._upload().json()["id"]
        deleted = self.client.delete(
            f"/api/v1/app/datasets/{dataset_id}")
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(self._demo()["uploads_used"], 1)

    def test_trinta_perguntas_e_31_recusada(self):
        self._conta_demo()
        # Sem base, pergunta recusada nao consome.
        self.assertEqual(self._ask().status_code, 404)
        self.assertEqual(self._demo()["questions_used"], 0)
        self._upload()
        for _ in range(DEMO_QUESTION_LIMIT):
            self.assertEqual(self._ask().status_code, 200)
        refused = self._ask()
        self.assertEqual(refused.status_code, 403)
        self.assertIn(
            "30 perguntas", refused.json()["error"]["message"])
        self.assertEqual(self._demo()["questions_used"], 30)

    def test_demo_expirada_bloqueia_upload_e_pergunta(self):
        self._conta_demo()
        self._upload()
        self._expire()
        self.assertFalse(self._demo()["active"])
        up = self._upload(b"categoria;valor\na;1\n", "nova.csv")
        self.assertEqual(up.status_code, 403)
        self.assertIn("15 dias", up.json()["error"]["message"])
        self.assertEqual(self._ask().status_code, 403)
        self.assertEqual(self._demo()["questions_used"], 0)

    def test_contadores_isolados_entre_contas(self):
        self._conta_demo()
        self._upload()
        self._ask()
        self.client.post("/api/v1/auth/logout", json={})
        self._conta_demo(account="demo-b", email="bia@exemplo.example")
        demo = self._demo()
        self.assertEqual(demo["uploads_used"], 0)
        self.assertEqual(demo["questions_used"], 0)
        self.assertEqual(self._ask().status_code, 404)

    def test_um_celular_pareado_na_demo(self):
        self._conta_demo()
        self._upload()
        invite = self.client.post(
            "/api/v1/companion/invites", json={"context": "personal"})
        self.assertEqual(invite.status_code, 201)
        payload = json.loads(invite.json()["qr_payload"])
        token = "token-aparelho-sintetico"
        claim = self.client.post("/api/v1/companion/claim", json={
            "pairing_id": invite.json()["pairing_id"],
            "credential": payload["token"],
            "device_name": "Celular sintetico",
            "session_hash": hashlib.sha256(
                token.encode()).hexdigest()})
        self.assertEqual(claim.status_code, 200, claim.text)
        approved = self.client.post(
            "/api/v1/companion/invites/"
            f"{invite.json()['pairing_id']}/approve",
            json={})
        self.assertEqual(approved.status_code, 200, approved.text)
        # Segundo celular: convite recusado com mensagem clara.
        second = self.client.post(
            "/api/v1/companion/invites", json={"context": "personal"})
        self.assertEqual(second.status_code, 403)
        self.assertIn("1 celular", second.json()["error"]["message"])
        # Pergunta do acompanhante consome do mesmo contador.
        answer = self.client.post(
            "/api/v1/companion/ask",
            json={"question": "Qual o total de valor?",
                  "context": "personal"},
            headers={"X-Companion-Token": token})
        self.assertEqual(answer.status_code, 200, answer.text)
        self.assertEqual(self._demo()["questions_used"], 1)

    # -- arquivo de 30 MB ---------------------------------------------
    def test_limites_declarados_30mb_linhas_colunas(self):
        self.assertEqual(MAX_UPLOAD_BYTES, 30 * 1024 * 1024)
        self.assertEqual(MAX_ROWS, 20000)
        self.assertEqual(MAX_COLUMNS, 50)

    def test_acima_de_30mb_recusado_sem_consumir(self):
        self._conta_demo()
        big = b"a;b\n" + b"1;2\n" * (8 * 1024 * 1024)
        self.assertGreater(len(big), MAX_UPLOAD_BYTES)
        refused = self._upload(big, "grande.csv")
        # Teto de corpo da rota de upload: 413 acima de 30 MB.
        self.assertEqual(refused.status_code, 413)
        self.assertEqual(self._demo()["uploads_used"], 0)
        with self.assertRaises(ValueError) as ctx:
            parse_upload("grande.csv", big)
        self.assertIn("30 MB", str(ctx.exception))

    def test_upload_entre_10_e_30mb_aceito(self):
        self._conta_demo()
        raw = b"categoria;valor\n" + (
            b"a" * 600 + b";1\n") * MAX_ROWS
        self.assertGreater(len(raw), 10 * 1024 * 1024)
        self.assertLess(len(raw), MAX_UPLOAD_BYTES)
        sent = self._upload(raw, "grande.csv")
        self.assertEqual(sent.status_code, 201, sent.text[:200])
        self.assertEqual(self._demo()["uploads_used"], 1)

    def test_csv_grande_dentro_do_limite_aceito(self):
        rows = parse_upload(
            "grande.csv",
            b"categoria;valor\n" + b"a;1\n" * MAX_ROWS)
        self.assertEqual(len(rows), MAX_ROWS)

    def test_acima_de_linhas_e_colunas_recusado(self):
        with self.assertRaises(ValueError):
            parse_upload(
                "linhas.csv",
                b"a;b\n" + b"1;2\n" * (MAX_ROWS + 1))
        header = ";".join(f"c{i}" for i in range(MAX_COLUMNS + 1))
        values = ";".join("1" for _ in range(MAX_COLUMNS + 1))
        with self.assertRaises(ValueError):
            parse_upload("colunas.csv", f"{header}\n{values}\n".encode())

    def test_conteudo_invalido_recusado(self):
        with self.assertRaises(ValueError):
            parse_upload("falso.xlsx", b"nao-e-zip")
        with self.assertRaises(ValueError):
            parse_upload("binario.csv", b"a;b\n\x00;1\n")

    def test_tela_cadastro_completo_e_uso_restante(self):
        page = self.client.get("/app/pergunta.html")
        self.assertEqual(page.status_code, 200)
        for trecho in ("Nome completo", "Tipo de conta",
                       "Confirmar senha", "termos de uso",
                       "15 dias", "30 MB", "area-demo", "demo-uso",
                       "nuvem paga"):
            self.assertIn(trecho, page.text)
        script = self.client.get("/app/pergunta.js").text
        self.assertIn("terms_accepted", script)
        self.assertIn("mostrarDemo", script)
        self.assertNotIn("localStorage", script)

    def test_termos_link_versao_e_aceite_registrado(self):
        page = self.client.get("/app/pergunta.html").text
        self.assertIn('href="termos.html"', page)
        self.assertIn(TERMS_VERSION, page)
        termos = self.client.get("/app/termos.html")
        self.assertEqual(termos.status_code, 200)
        for trecho in ("15 dias", "Sem fidelidade", "LGPD",
                       "nuvem paga", "IA pode errar", TERMS_VERSION):
            self.assertIn(trecho, termos.text)
        self.assertEqual(self._register().status_code, 201)
        with open(self.tmp.name + "/users.json",
                  encoding="utf-8") as fh:
            stored = json.load(fh)
        user = stored["users"][0]
        self.assertEqual(user["terms_version"], TERMS_VERSION)
        self.assertIsInstance(user["terms_accepted_at"], int)

    def test_versao_antiga_dos_termos_recusada(self):
        body = _body()
        body["terms_version"] = "2026-12-21"
        sent = self.client.post("/api/v1/auth/register", json=body)
        self.assertEqual(sent.status_code, 422)

    def test_resposta_nao_salva_sem_nuvem_paga_consentimento(self):
        from src.answer_history.policy import (
            answer_history_status,
            can_save_answers,
            save_answer,
        )

        self.assertFalse(can_save_answers("demo", True))
        self.assertFalse(can_save_answers("paid_cloud", False))
        self.assertFalse(can_save_answers(None, True))
        self.assertTrue(can_save_answers("paid_cloud", True))
        # Nesta fase nem com flag simulada ha upload real.
        for plan, consent in (("demo", True), ("paid_cloud", False),
                              ("paid_cloud", True)):
            with self.assertRaises(PermissionError):
                save_answer("demo-a", "pergunta", "resposta",
                            plan=plan, explicit_consent=consent)
        self.assertFalse(answer_history_status()["saved"])
        self._conta_demo()
        self._upload()
        answer = self._ask()
        self.assertEqual(answer.status_code, 200)
        self.assertFalse(answer.json()["answer_history"]["saved"])
        self.assertEqual(
            answer.json()["answer_history"]["requires"], "paid_cloud")
        self.assertFalse(self._demo()["answer_history_saved"])
        # O texto da resposta nao fica em historico persistente.
        for root in (self.tmp.name, self.tmp.name + "-cl"):
            for dirpath, _dirs, files in os.walk(root):
                for name in files:
                    text = open(os.path.join(dirpath, name),
                                encoding="utf-8",
                                errors="ignore").read()
                    self.assertNotIn("O total de valor em", text)

    def _provision_admin(self):
        import hashlib as _hashlib

        salt = bytes.fromhex("11" * 16)
        digest = _hashlib.pbkdf2_hmac(
            "sha256", b"senha-dono-sintetica-123", salt, 1000)
        os.environ["LLM_ADMIN_EMAIL"] = "dono@exemplo.example"
        os.environ["LLM_ADMIN_PASSWORD_PBKDF2"] = (
            f"{salt.hex()}:1000:{digest.hex()}")

    def test_admin_provisionado_login_ferramentas_e_revogacao(self):
        self._provision_admin()
        try:
            self._conta_demo()
            # Cliente comum nao acessa ferramentas do dono.
            self.assertEqual(
                self.client.get("/api/v1/auth/admin/tools")
                .status_code, 401)
            wrong = self.client.post(
                "/api/v1/auth/admin/login",
                json={"email": "dono@exemplo.example",
                      "password": "senha-errada-sintetica"})
            self.assertEqual(wrong.status_code, 401)
            # Senha do cliente nao vira admin.
            client_as_admin = self.client.post(
                "/api/v1/auth/admin/login",
                json={"email": "ana@exemplo.example",
                      "password": PASSWORD})
            self.assertEqual(client_as_admin.status_code, 401)
            logged = self.client.post(
                "/api/v1/auth/admin/login",
                json={"email": "dono@exemplo.example",
                      "password": "senha-dono-sintetica-123"})
            self.assertEqual(logged.status_code, 200, logged.text)
            self.assertNotIn("senha-dono", logged.text)
            tools = self.client.get("/api/v1/auth/admin/tools")
            self.assertEqual(tools.status_code, 200)
            self.assertEqual(tools.json()["demo_limits"]["days"], 15)
            self.assertFalse(tools.json()["client_data_access"])
            self.assertNotIn("ana@exemplo.example", tools.text)
            out = self.client.post(
                "/api/v1/auth/admin/logout", json={})
            self.assertEqual(out.status_code, 200)
            self.assertEqual(
                self.client.get("/api/v1/auth/admin/tools")
                .status_code, 401)
            # Auditoria sem segredo nem dado de cliente.
            raw = open(os.path.join(self.tmp.name, "users.json"),
                       encoding="utf-8").read()
            self.assertIn("admin_login", raw)
            self.assertNotIn("senha-dono-sintetica-123", raw)
        finally:
            os.environ.pop("LLM_ADMIN_EMAIL", None)
            os.environ.pop("LLM_ADMIN_PASSWORD_PBKDF2", None)

    def test_admin_sem_provisionamento_nao_existe(self):
        os.environ.pop("LLM_ADMIN_EMAIL", None)
        os.environ.pop("LLM_ADMIN_PASSWORD_PBKDF2", None)
        os.environ.pop("LLM_ADMIN_CONFIG_FILE", None)
        refused = self.client.post(
            "/api/v1/auth/admin/login",
            json={"email": "dono@exemplo.example",
                  "password": "qualquer-senha-sintetica"})
        self.assertEqual(refused.status_code, 401)

    def test_bloqueios_dizem_plano_necessario(self):
        self._conta_demo()
        for i in range(3):
            self._upload(f"categoria;valor\na;{i}\n".encode(),
                         f"v{i}.csv")
        refused = self._upload(b"categoria;valor\na;9\n", "extra.csv")
        message = refused.json()["error"]["message"]
        self.assertIn("0 restantes", message)
        self.assertIn("plano Pessoal ou Empresa", message)
        page = self.client.get("/app/pergunta.html").text
        self.assertIn("Dono/administrador", page)
        self.assertIn("nuvem paga", page)

    def test_lista_clientes_somente_admin_metadados_minimos(self):
        self._provision_admin()
        try:
            self._conta_demo()
            # Cliente comum nunca lista clientes.
            self.assertEqual(
                self.client.get("/api/v1/auth/admin/clients")
                .status_code, 401)
            self.client.post(
                "/api/v1/auth/admin/login",
                json={"email": "dono@exemplo.example",
                      "password": "senha-dono-sintetica-123"})
            listed = self.client.get(
                "/api/v1/auth/admin/clients?limit=1&offset=0")
            self.assertEqual(listed.status_code, 200)
            self.assertEqual(listed.json()["total"], 1)
            client = listed.json()["clients"][0]
            self.assertEqual(client["name"], "Ana Sintetica")
            self.assertEqual(client["status"], "demo_active")
            for forbidden in ("password", "password_hash", "salt",
                              "token", "rows", "answer"):
                self.assertNotIn(forbidden, client)
            found = self.client.get(
                "/api/v1/auth/admin/clients?q=empresa%20exemplo")
            self.assertEqual(found.json()["total"], 1)
            missing = self.client.get(
                "/api/v1/auth/admin/clients?q=ninguem")
            self.assertEqual(missing.json()["total"], 0)
            too_long = self.client.get(
                "/api/v1/auth/admin/clients?q=" + "a" * 101)
            self.assertEqual(too_long.status_code, 422)
        finally:
            os.environ.pop("LLM_ADMIN_EMAIL", None)
            os.environ.pop("LLM_ADMIN_PASSWORD_PBKDF2", None)

    def test_injecao_recusada_ou_literal_sem_quebrar_isolamento(self):
        # SQL/JSON/XSS/path traversal em cadastro: recusado ou
        # tratado como texto literal, nunca executado.
        for payload in (
                {"email": "ana@exemplo.example' OR '1'='1"},
                {"name": "<script>alert(1)</script>"},
                {"account": "../outra-conta"}):
            body = _body()
            body.update(payload)
            refused = self.client.post(
                "/api/v1/auth/register", json=body)
            self.assertIn(refused.status_code, (401, 403, 409, 422),
                          (payload, refused.text))
        self._conta_demo()
        self._provision_admin()
        try:
            self.client.post(
                "/api/v1/auth/admin/login",
                json={"email": "dono@exemplo.example",
                      "password": "senha-dono-sintetica-123"})
            injected = self.client.get(
                "/api/v1/auth/admin/clients",
                params={"q": "' OR '1'='1"})
            self.assertEqual(injected.status_code, 200)
            self.assertEqual(injected.json()["total"], 0)
        finally:
            os.environ.pop("LLM_ADMIN_EMAIL", None)
            os.environ.pop("LLM_ADMIN_PASSWORD_PBKDF2", None)

    def test_manifesto_atualizacao_servidor_proprio_fail_closed(self):
        import hashlib as _hashlib

        from src.updates.policy import (
            validate_update_manifest,
            verify_package,
        )

        package = b"pacote-sintetico"
        manifest = {
            "version": "1.2.3",
            "sha256": _hashlib.sha256(package).hexdigest(),
            "signature": "assinatura-sintetica-de-teste-123456",
            "channel": "own_server",
            "approved_by_owner": True,
            "rollback_available": True,
        }
        self.assertTrue(verify_package(manifest, package))
        self.assertFalse(verify_package(manifest, b"outro"))
        for broken in (
                {**manifest, "approved_by_owner": False},
                {**manifest, "channel": "publico"},
                {**manifest, "signature": ""},
                {**manifest, "rollback_available": False}):
            with self.assertRaises(ValueError):
                validate_update_manifest(broken)

    def test_armazenamento_corrompido_falha_fechado(self):
        self._conta_demo()
        path = os.path.join(self.tmp.name, "users.json")
        data = json.load(open(path, encoding="utf-8"))
        data["demos"] = {"demo-a": {"started_at": "x"}}
        json.dump(data, open(path, "w", encoding="utf-8"))
        self.assertEqual(
            self.client.get("/api/v1/auth/demo").status_code, 503)
        self.assertEqual(self._upload().status_code, 503)


if __name__ == "__main__":
    unittest.main()
