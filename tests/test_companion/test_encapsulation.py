"""Gaps #346: encapsulamento .exe + QR + PWA instalavel.

Dados 100% sinteticos. Convite de uso unico com expiracao curta,
aprovacao na propria conta, revogacao, isolamento entre contas,
pergunta do acompanhante com fontes, manifest/service worker
servidos sem cachear API e receita do .exe com frontend/artes.
Build Windows real NAO e provado aqui (#249, PC do dono).
"""
import hashlib
import json
import os
import secrets
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("LLM_API_KEY", "test-full-key")
os.environ.setdefault("LLM_API_KEY_READONLY", "test-read-key")

from fastapi.testclient import TestClient  # noqa: E402

from src.api.app import app  # noqa: E402
from src.api.dependencies import (  # noqa: E402
    get_app_dataset_store,
    get_companion_store,
    get_user_auth_store,
)
from src.api.routes_companion import reset_companion_attempts  # noqa: E402
from src.api.routes_user_auth import reset_login_attempts  # noqa: E402
from src.app_datasets.store import AppDatasetStore  # noqa: E402
from src.companion.store import CompanionStore  # noqa: E402
from src.desktop.config import DesktopConfig  # noqa: E402
from src.desktop.launcher import APP_PATH, build_plan, launch  # noqa: E402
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
REPO = Path(__file__).resolve().parents[2]


class TestEncapsulation(unittest.TestCase):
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
        self.companion = CompanionStore(
            directory=Path(self.tmp.name + "-companion"))
        app.dependency_overrides[get_user_auth_store] = lambda: self.auth
        app.dependency_overrides[get_app_dataset_store] = (
            lambda: self.datasets)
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

    def _convite(self):
        resp = self.client.post("/api/v1/companion/invites",
                                json={"context": "personal"})
        self.assertEqual(resp.status_code, 201)
        return resp.json()

    def _claim(self, invite, credential=None):
        token = secrets.token_hex(32)
        payload = json.loads(invite["qr_payload"])
        resp = self.client.post("/api/v1/companion/claim", json={
            "pairing_id": invite["pairing_id"],
            "credential": credential or payload["token"],
            "device_name": "iPhone sintetico",
            "session_hash": hashlib.sha256(token.encode()).hexdigest(),
        })
        return resp, token

    def test_launcher_abre_tela_real_em_loopback(self):
        cfg = DesktopConfig(data_dir=Path(self.tmp.name) / "pc")
        plan = build_plan(cfg)
        self.assertEqual(APP_PATH, "/app/pergunta.html")
        self.assertTrue(plan.url.startswith("http://127.0.0.1:"))
        self.assertTrue(plan.url.endswith("/app/pergunta.html"))
        seen = {}
        launch(config=cfg,
               server_runner=lambda p: seen.setdefault("server", p),
               window=lambda url: seen.setdefault("window", url))
        self.assertTrue(seen["window"].startswith("http://127.0.0.1:"))
        self.assertTrue(seen["window"].endswith("/app/pergunta.html"))
        self.assertTrue(cfg.database_dir.exists())
        self.assertFalse(cfg.session_cache_dir.exists())

    def test_receita_exe_inclui_frontend_e_artes(self):
        spec = (REPO / "packaging/windows/pergunta-ai.spec").read_text(
            encoding="utf-8")
        self.assertIn('"frontend"', spec)
        self.assertIn("manifesto-aplicado.json", spec)
        self.assertIn('"app", "exe"', spec)
        self.assertIn('name="PerguntaAi"', spec)
        self.assertIn("icon=_ICON", spec)
        self.assertIn("sha256", spec)
        self.assertTrue((REPO / "frontend/pergunta.html").is_file())
        self.assertTrue((REPO / "frontend/companion.html").is_file())

    def test_convite_exige_sessao_e_qr_sem_segredo(self):
        self.assertEqual(
            self.client.post("/api/v1/companion/invites",
                             json={}).status_code, 401)
        self._conta()
        invite = self._convite()
        payload = json.loads(invite["qr_payload"])
        for forbidden in ("password", "api_key", "host", "port", "ip",
                          "path", "account"):
            self.assertNotIn(forbidden, payload)
        self.assertGreater(invite["expires_at"], 0)

    def test_fluxo_pareamento_pergunta_e_revogacao(self):
        self._conta()
        upload = self.client.post(
            "/api/v1/app/datasets?context=personal",
            content=CSV,
            headers={"X-Filename": "vendas.csv",
                     "Content-Type": "application/octet-stream"})
        self.assertEqual(upload.status_code, 201)
        invite = self._convite()
        claim, token = self._claim(invite)
        self.assertEqual(claim.status_code, 200)
        self.assertEqual(claim.json()["state"],
                         "pending_pc_confirmation")
        headers = {"X-Companion-Token": token}
        status = self.client.get("/api/v1/companion/status",
                                 headers=headers)
        self.assertEqual(status.json()["state"],
                         "pending_pc_confirmation")
        self.assertFalse(status.json()["can_ask"])
        pending = self.client.get("/api/v1/companion/pending")
        self.assertEqual(len(pending.json()["pending"]), 1)
        approved = self.client.post(
            f"/api/v1/companion/invites/{invite['pairing_id']}/approve",
            json={})
        self.assertEqual(approved.status_code, 200)
        self.assertNotIn("session_token", approved.json())
        status = self.client.get("/api/v1/companion/status",
                                 headers=headers)
        self.assertEqual(status.json()["state"], "online")
        ask = self.client.post(
            "/api/v1/companion/ask",
            json={"question": "qual o total de valor?",
                  "context": "personal"}, headers=headers)
        self.assertEqual(ask.status_code, 200)
        self.assertIn("36", ask.json()["answer"].replace(".", ""))
        self.assertTrue(ask.json()["sources"])
        devices = self.client.get("/api/v1/companion/devices")
        device_id = devices.json()["devices"][0]["device_id"]
        revoked = self.client.delete(
            f"/api/v1/companion/devices/{device_id}")
        self.assertEqual(revoked.status_code, 200)
        self.assertEqual(
            self.client.get("/api/v1/companion/status",
                            headers=headers).status_code, 401)

    def test_uso_unico_e_erro_generico(self):
        self._conta()
        invite = self._convite()
        first, _ = self._claim(invite)
        self.assertEqual(first.status_code, 200)
        second, _ = self._claim(invite)
        self.assertEqual(second.status_code, 401)
        invite2 = self._convite()
        wrong, _ = self._claim(invite2, credential="errado")
        self.assertEqual(wrong.status_code, 401)
        self.assertEqual(second.json(), wrong.json())

    def test_isolamento_entre_contas(self):
        self._conta()
        invite = self._convite()
        claim, _ = self._claim(invite)
        self.assertEqual(claim.status_code, 200)
        self.client.post("/api/v1/auth/logout", json={})
        self._conta("conta-b", "bia@empresa.example")
        self.assertEqual(
            self.client.get("/api/v1/companion/pending").json(),
            {"pending": []})
        self.assertEqual(
            self.client.get("/api/v1/companion/devices").json(),
            {"devices": []})
        self.assertEqual(self.client.post(
            f"/api/v1/companion/invites/{invite['pairing_id']}/approve",
            json={}).status_code, 404)

    def test_token_do_aparelho_so_como_hash_no_disco(self):
        self._conta()
        invite = self._convite()
        _, token = self._claim(invite)
        raw = (Path(self.tmp.name + "-companion")
               / "pairing.json").read_text(encoding="utf-8")
        self.assertNotIn(token, raw)
        self.assertNotIn(invite["manual_code"], raw)
        payload = json.loads(invite["qr_payload"])
        self.assertNotIn(payload["token"], raw)

    def test_pwa_manifest_service_worker_e_tela_movel(self):
        manifest = self.client.get("/app/manifest.webmanifest")
        self.assertEqual(manifest.status_code, 200)
        self.assertIn("manifest+json",
                      manifest.headers["content-type"])
        data = manifest.json()
        self.assertEqual(data["name"], "Pergunta aí")
        self.assertEqual(data["start_url"], "/app/pergunta.html")
        sizes = {icon["sizes"] for icon in data["icons"]}
        self.assertIn("192x192", sizes)
        self.assertIn("512x512", sizes)
        sw = self.client.get("/app/service-worker.js")
        self.assertEqual(sw.status_code, 200)
        self.assertIn("/api/", sw.text)
        self.assertIn("startsWith", sw.text)
        page = self.client.get("/app/companion.html")
        self.assertEqual(page.status_code, 200)
        self.assertIn("form-parear", page.text)
        script = self.client.get("/app/companion.js")
        self.assertNotIn("localStorage", script.text)
        self.assertNotIn("sessionStorage", script.text)
        pergunta = self.client.get("/app/pergunta.html")
        self.assertIn("manifest.webmanifest", pergunta.text)
        self.assertIn("area-celular", pergunta.text)


if __name__ == "__main__":
    unittest.main()
