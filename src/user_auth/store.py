"""Cadastro/login de usuario com senha e sessao (gaps #346).

Camada acima da autenticacao por chave de conta (#368): cada usuario
pertence a uma conta e a sessao dele so autoriza aquela conta.

Seguranca:
- senha guardada apenas como PBKDF2-HMAC-SHA256 com salt aleatorio
  por usuario (stdlib, sem dependencia nova); comparacao em tempo
  constante; senha nunca aparece em resposta ou log;
- token de sessao opaco (secrets.token_urlsafe), guardado no
  servidor apenas como SHA-256, com expiracao e revogacao (logout);
- armazenamento JSON atomico local (mesmo padrao do aprendizado
  isolado), arquivo 0600; arquivo corrompido ou configuracao
  malformada falha fechado (AuthStoreUnavailable -> 503), nunca
  vira acesso liberado.

Limite honesto: persistencia local de instancia unica. Multi-
instancia exige banco compartilhado (gap registrado em
docs/user-auth/README.md).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
import uuid
from pathlib import Path

_lock = threading.Lock()

ACCOUNT_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD_LEN = 10
MAX_PASSWORD_LEN = 256
DEFAULT_ITERATIONS = 600_000
DEFAULT_SESSION_TTL_SECONDS = 12 * 60 * 60
DEFAULT_PASSWORD_RESET_TTL_SECONDS = 60 * 60
DEFAULT_EMAIL_VERIFICATION_TTL_SECONDS = 24 * 60 * 60

# Demonstracao aprovada pelo dono em 2026-12-21: 15 dias, 3 uploads,
# 30 perguntas, 30 MB por arquivo, 1 acesso e 1 celular pareado.
DEMO_DAYS = 15
DEMO_UPLOAD_LIMIT = 3
DEMO_QUESTION_LIMIT = 30
DEMO_MAX_FILE_BYTES = 30 * 1024 * 1024
DEMO_ACCESS_LIMIT = 1
DEMO_DEVICE_LIMIT = 1
TERMS_VERSION = "2026-12-21.1"
TERMS_DATE = "2026-12-21"
ACCOUNT_TYPES = {"personal": "personal", "pessoal": "personal",
                 "company": "company", "empresa": "company"}


class AuthStoreUnavailable(Exception):
    """Armazenamento/configuracao indisponivel: falhar fechado."""


class DuplicateUser(Exception):
    """Cadastro duplicado (mensagem generica na API)."""


class DemoLimitExceeded(Exception):
    """Limite/expiracao da demonstracao (mensagem clara na API)."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _clean_text(value, field: str, minimum: int, maximum: int) -> str:
    text = " ".join(str(value or "").split())
    if any(c in text for c in "<>") or any(
            ord(c) < 32 for c in text) or not (
            minimum <= len(text) <= maximum):
        raise ValueError(f"{field} invalido")
    return text


def validate_profile(profile: dict | None) -> dict:
    """Valida o cadastro completo; nunca devolve senha nem segredo."""
    if not isinstance(profile, dict):
        raise ValueError("cadastro completo obrigatorio")
    account_type = ACCOUNT_TYPES.get(
        str(profile.get("account_type") or "").strip().casefold())
    if account_type is None:
        raise ValueError("tipo de conta invalido: pessoal ou empresa")
    name = _clean_text(profile.get("name"), "nome", 2, 120)
    company_raw = str(profile.get("company") or "").strip()
    if account_type == "company":
        company = _clean_text(company_raw, "empresa", 2, 160)
    elif company_raw:
        company = _clean_text(company_raw, "empresa", 2, 160)
    else:
        company = ""
    if profile.get("terms_accepted") is not True:
        raise ValueError(
            "aceite dos termos e da privacidade obrigatorio")
    if profile.get("terms_version") != TERMS_VERSION:
        raise ValueError(
            "versao dos termos desatualizada: leia e aceite a atual")
    return {"name": name, "company": company,
            "account_type": account_type}


def _iterations() -> int:
    raw = os.environ.get("LLM_USER_AUTH_PBKDF2_ITERATIONS") or ""
    if not raw.strip():
        return DEFAULT_ITERATIONS
    try:
        value = int(raw)
    except ValueError:
        raise AuthStoreUnavailable("iterations malformado") from None
    if value < 1_000:
        raise AuthStoreUnavailable("iterations abaixo do minimo")
    return value


def session_ttl_seconds() -> int:
    raw = os.environ.get("LLM_SESSION_TTL_SECONDS") or ""
    if not raw.strip():
        return DEFAULT_SESSION_TTL_SECONDS
    try:
        value = int(raw)
    except ValueError:
        raise AuthStoreUnavailable("ttl malformado") from None
    if value < 60 or value > 30 * 24 * 60 * 60:
        raise AuthStoreUnavailable("ttl fora do intervalo")
    return value


def password_reset_ttl_seconds() -> int:
    raw = os.environ.get("LLM_PASSWORD_RESET_TTL_SECONDS") or ""
    if not raw.strip():
        return DEFAULT_PASSWORD_RESET_TTL_SECONDS
    try:
        value = int(raw)
    except ValueError:
        raise AuthStoreUnavailable("reset ttl malformado") from None
    if value < 300 or value > 24 * 60 * 60:
        raise AuthStoreUnavailable("reset ttl fora do intervalo")
    return value


def email_verification_ttl_seconds() -> int:
    raw = os.environ.get("LLM_EMAIL_VERIFICATION_TTL_SECONDS") or ""
    if not raw.strip():
        return DEFAULT_EMAIL_VERIFICATION_TTL_SECONDS
    try:
        value = int(raw)
    except ValueError:
        raise AuthStoreUnavailable(
            "email verification ttl malformado") from None
    if value < 300 or value > 7 * 24 * 60 * 60:
        raise AuthStoreUnavailable(
            "email verification ttl fora do intervalo")
    return value


def require_email_verification() -> bool:
    """Exigencia opt-in do servidor (padrao desligada).

    Desligada, o estado verificado e registrado mas nao bloqueia
    login/sessao (beta atual nao fica trancado). Ligada (=1),
    usuario sem e-mail verificado nao autentica nem usa sessao.
    Valor malformado falha fechado.
    """
    raw = (os.environ.get(
        "LLM_REQUIRE_EMAIL_VERIFICATION") or "").strip()
    if raw in ("", "0"):
        return False
    if raw == "1":
        return True
    raise AuthStoreUnavailable(
        "require email verification malformado")


def _hash_password(password: str, salt: bytes, iterations: int) -> str:
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, iterations)
    return digest.hex()


def _token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class UserAuthStore:
    """Usuarios e sessoes em um JSON atomico local."""

    def __init__(self, root=None):
        self.root = Path(
            root
            or os.environ.get("LLM_USER_AUTH_DIR")
            or "data/user-auth"
        )

    @property
    def _path(self) -> Path:
        return self.root / "users.json"

    def _load(self) -> dict:
        if not self._path.exists():
            return {"users": [], "sessions": [], "password_resets": [],
                    "email_verifications": [], "demos": {},
                    "admin_sessions": [], "admin_audit": []}
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise AuthStoreUnavailable("armazenamento ilegivel") from exc
        if not isinstance(data, dict) or not isinstance(
                data.get("users"), list) or not isinstance(
                data.get("sessions"), list):
            raise AuthStoreUnavailable("armazenamento malformado")
        # Compatibilidade: contas anteriores a demonstracao nao tem
        # a chave e seguem grandfathered (sem contadores novos).
        demos = data.setdefault("demos", {})
        if not isinstance(demos, dict) or any(
                not isinstance(v, dict) for v in demos.values()):
            raise AuthStoreUnavailable("armazenamento malformado")
        for key in ("admin_sessions", "admin_audit"):
            if not isinstance(data.setdefault(key, []), list):
                raise AuthStoreUnavailable("armazenamento malformado")
        # Compatibilidade com arquivos do PR #370 (sem a chave).
        resets = data.setdefault("password_resets", [])
        if not isinstance(resets, list):
            raise AuthStoreUnavailable("armazenamento malformado")
        # Compatibilidade com arquivos anteriores a verificacao.
        verifications = data.setdefault("email_verifications", [])
        if not isinstance(verifications, list):
            raise AuthStoreUnavailable("armazenamento malformado")
        return data

    def _save(self, data: dict) -> None:
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            try:
                os.chmod(self.root, 0o700)
            except OSError:
                pass
            tmp = self._path.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(data, ensure_ascii=False, sort_keys=True),
                encoding="utf-8")
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
            os.replace(tmp, self._path)
        except OSError as exc:
            raise AuthStoreUnavailable("armazenamento indisponivel") from exc

    # -- cadastro ---------------------------------------------------
    def register(self, account: str, email: str, password: str,
                 profile: dict | None = None,
                 require_profile: bool = False,
                 now: float | None = None) -> dict:
        """Cadastra usuario; com perfil completo inicia a demonstracao.

        Compatibilidade honesta: payload legado (operador/chave da
        conta, sem perfil) continua aceito e a conta fica
        grandfathered, sem contadores de demonstracao. Cadastro
        aberto (require_profile=True) exige nome, tipo, empresa
        quando empresa, aceite de termos/privacidade e confirmacao
        de senha, e cria a demonstracao de 15 dias da conta. Conta
        em demonstracao tem 1 acesso: novo usuario nela e recusado.
        """
        account = (account or "").strip()
        email = (email or "").strip().lower()
        if not ACCOUNT_RE.match(account):
            raise ValueError("conta invalida")
        if not EMAIL_RE.match(email) or len(email) > 254:
            raise ValueError("e-mail invalido")
        if not isinstance(password, str) or not (
                MIN_PASSWORD_LEN <= len(password) <= MAX_PASSWORD_LEN):
            raise ValueError(
                f"senha deve ter entre {MIN_PASSWORD_LEN} e "
                f"{MAX_PASSWORD_LEN} caracteres")
        clean = None
        if profile is not None or require_profile:
            clean = validate_profile(profile)
            confirmation = (profile or {}).get("password_confirmation")
            if confirmation != password:
                raise ValueError("confirmacao de senha nao confere")
        created = int(now if now is not None else time.time())
        iterations = _iterations()
        salt = secrets.token_bytes(16)
        user = {
            "id": uuid.uuid4().hex,
            "account": account,
            "email": email,
            "salt": salt.hex(),
            "password_hash": _hash_password(password, salt, iterations),
            "iterations": iterations,
            "created_at": created,
            "email_verified": False,
            "email_verified_at": None,
        }
        if clean is not None:
            user.update(clean)
            user["terms_accepted_at"] = created
            user["terms_version"] = TERMS_VERSION
        with _lock:
            data = self._load()
            if any(u.get("email") == email for u in data["users"]):
                raise DuplicateUser(email)
            demo = data["demos"].get(account)
            account_users = [u for u in data["users"]
                             if u.get("account") == account]
            if demo is not None and account_users:
                raise DemoLimitExceeded(
                    "DEMO_ACCESS_LIMIT",
                    "A demonstracao permite 1 acesso por conta. Para mais "
                    "usuarios, assine o plano Empresa (ate 5 acessos) "
                    "ou o adicional de acesso extra.")
            if require_profile and account_users:
                # Cadastro aberto nunca reivindica conta existente.
                raise DuplicateUser(account)
            data["users"].append(user)
            if clean is not None and demo is None and not account_users:
                data["demos"][account] = {
                    "plan": "demo",
                    "started_at": created,
                    "expires_at": created + DEMO_DAYS * 24 * 60 * 60,
                    "uploads_used": 0,
                    "questions_used": 0,
                }
            self._save(data)
            status = self._demo_status(data, account, created)
        return {"id": user["id"], "account": account, "email": email,
                "email_verified": False,
                "name": user.get("name", ""),
                "company": user.get("company", ""),
                "account_type": user.get("account_type", ""),
                "demo": status}

    # -- demonstracao -----------------------------------------------
    @staticmethod
    def _demo_status(data: dict, account: str, now: int) -> dict | None:
        demo = data.get("demos", {}).get(account)
        if demo is None:
            return None
        try:
            started = int(demo["started_at"])
            expires = int(demo["expires_at"])
            uploads = int(demo["uploads_used"])
            questions = int(demo["questions_used"])
        except (KeyError, TypeError, ValueError) as exc:
            raise AuthStoreUnavailable(
                "registro de demonstracao malformado") from exc
        if uploads < 0 or questions < 0 or expires <= started:
            raise AuthStoreUnavailable(
                "registro de demonstracao malformado")
        return {
            "plan": "demo",
            "active": now < expires,
            "started_at": started,
            "expires_at": expires,
            "days": DEMO_DAYS,
            "uploads_used": uploads,
            "uploads_limit": DEMO_UPLOAD_LIMIT,
            "uploads_remaining": max(0, DEMO_UPLOAD_LIMIT - uploads),
            "questions_used": questions,
            "questions_limit": DEMO_QUESTION_LIMIT,
            "questions_remaining": max(
                0, DEMO_QUESTION_LIMIT - questions),
            "max_file_bytes": DEMO_MAX_FILE_BYTES,
            "access_limit": DEMO_ACCESS_LIMIT,
            "device_limit": DEMO_DEVICE_LIMIT,
            # Respostas guardadas somente na nuvem paga (decisao
            # do dono em 2026-12-21); demo nao salva historico.
            "answer_history_saved": False,
            "answer_history_requires": "paid_cloud",
        }

    def demo_status(self, account: str,
                    now: float | None = None) -> dict | None:
        """Uso restante da demonstracao; None = conta grandfathered."""
        current = int(now if now is not None else time.time())
        with _lock:
            return self._demo_status(self._load(), account, current)

    def _check_demo_locked(self, data, account, now, kind):
        status = self._demo_status(data, account, now)
        if status is None:
            return None
        if not status["active"]:
            raise DemoLimitExceeded(
                "DEMO_EXPIRED",
                "Sua demonstracao de 15 dias terminou (0 dias restantes). "
                "Para continuar, assine o plano Pessoal ou Empresa.")
        if kind == "upload" and status["uploads_remaining"] <= 0:
            raise DemoLimitExceeded(
                "DEMO_UPLOAD_LIMIT",
                "Limite da demonstracao atingido: 3 de 3 uploads usados, "
                "0 restantes. Excluir planilha nao devolve credito. "
                "Para mais uploads, assine o plano Pessoal ou Empresa.")
        if kind == "question" and status["questions_remaining"] <= 0:
            raise DemoLimitExceeded(
                "DEMO_QUESTION_LIMIT",
                "Limite da demonstracao atingido: 30 de 30 perguntas "
                "usadas, 0 restantes. Para mais perguntas, assine "
                "o plano Pessoal ou Empresa.")
        return status

    def check_demo(self, account: str, kind: str,
                   now: float | None = None) -> dict | None:
        current = int(now if now is not None else time.time())
        with _lock:
            return self._check_demo_locked(
                self._load(), account, current, kind)

    def reserve_upload(self, account: str,
                       now: float | None = None) -> dict | None:
        """Reserva atomica de 1 upload (so apos validar o arquivo)."""
        current = int(now if now is not None else time.time())
        with _lock:
            data = self._load()
            status = self._check_demo_locked(
                data, account, current, "upload")
            if status is None:
                return None
            data["demos"][account]["uploads_used"] += 1
            self._save(data)
            return self._demo_status(data, account, current)

    def release_upload(self, account: str,
                       now: float | None = None) -> None:
        """Devolve a reserva se a gravacao falhar apos reservar."""
        current = int(now if now is not None else time.time())
        with _lock:
            data = self._load()
            demo = data.get("demos", {}).get(account)
            if demo is not None and int(demo.get("uploads_used", 0)) > 0:
                demo["uploads_used"] = int(demo["uploads_used"]) - 1
                self._save(data)

    def consume_question(self, account: str,
                         now: float | None = None) -> dict | None:
        """Conta 1 pergunta respondida, atomicamente.

        Pergunta recusada (sem base, limite, expiracao) nao chama
        este metodo e portanto nao consome credito.
        """
        current = int(now if now is not None else time.time())
        with _lock:
            data = self._load()
            status = self._check_demo_locked(
                data, account, current, "question")
            if status is None:
                return None
            data["demos"][account]["questions_used"] += 1
            self._save(data)
            return self._demo_status(data, account, current)

    # -- login / sessao ---------------------------------------------
    def authenticate(self, email: str, password: str,
                     now: float | None = None) -> dict | None:
        """Retorna {user, token, expires_at} ou None (generico)."""
        email = (email or "").strip().lower()
        password = password if isinstance(password, str) else ""
        ttl = session_ttl_seconds()
        with _lock:
            data = self._load()
            user = next(
                (u for u in data["users"] if u.get("email") == email),
                None)
            if user is None:
                # Mesmo custo de um login real: nao vaza existencia
                # do e-mail pelo tempo de resposta.
                _hash_password(password, b"\x00" * 16, _iterations())
                return None
            try:
                salt = bytes.fromhex(user["salt"])
                iterations = int(user["iterations"])
                expected = str(user["password_hash"])
            except (KeyError, TypeError, ValueError) as exc:
                raise AuthStoreUnavailable(
                    "registro de usuario malformado") from exc
            candidate = _hash_password(password, salt, iterations)
            if not hmac.compare_digest(candidate, expected):
                return None
            if require_email_verification() and not user.get(
                    "email_verified"):
                # Generico como senha errada; o reenvio da
                # verificacao usa a rota propria anti-enumeracao.
                return None
            token = secrets.token_urlsafe(32)
            created = int(now if now is not None else time.time())
            session = {
                "token_hash": _token_digest(token),
                "user_id": user["id"],
                "account": user["account"],
                "email": user["email"],
                "created_at": created,
                "expires_at": created + ttl,
            }
            # Limpa sessoes expiradas ao gravar.
            data["sessions"] = [
                s for s in data["sessions"]
                if int(s.get("expires_at", 0)) > created]
            data["sessions"].append(session)
            self._save(data)
            return {
                "id": user["id"],
                "account": user["account"],
                "email": user["email"],
                "email_verified": bool(user.get("email_verified")),
                "name": user.get("name", ""),
                "company": user.get("company", ""),
                "account_type": user.get("account_type", ""),
                "demo": self._demo_status(
                    data, user["account"], created),
                "token": token,
                "expires_at": session["expires_at"],
            }

    def session_user(self, token: str | None,
                     now: float | None = None) -> dict | None:
        if not token:
            return None
        current = int(now if now is not None else time.time())
        digest = _token_digest(token)
        with _lock:
            data = self._load()
            for session in data["sessions"]:
                if hmac.compare_digest(
                        str(session.get("token_hash", "")), digest):
                    if int(session.get("expires_at", 0)) <= current:
                        return None
                    user = next(
                        (u for u in data["users"]
                         if u.get("id") == session.get("user_id")),
                        None)
                    verified = bool(
                        user and user.get("email_verified"))
                    if require_email_verification() and not verified:
                        return None
                    return {
                        "id": session.get("user_id"),
                        "account": session.get("account"),
                        "email": session.get("email"),
                        "email_verified": verified,
                        "name": (user or {}).get("name", ""),
                        "company": (user or {}).get("company", ""),
                        "account_type": (user or {}).get(
                            "account_type", ""),
                        "demo": self._demo_status(
                            data, session.get("account"), current),
                        "expires_at": session.get("expires_at"),
                    }
        return None

    def revoke(self, token: str | None) -> bool:
        if not token:
            return False
        digest = _token_digest(token)
        with _lock:
            data = self._load()
            before = len(data["sessions"])
            data["sessions"] = [
                s for s in data["sessions"]
                if not hmac.compare_digest(
                    str(s.get("token_hash", "")), digest)]
            if len(data["sessions"]) == before:
                return False
            self._save(data)
            return True


    # -- dono/administrador -----------------------------------------
    # Papel separado do cliente comum. Sem senha fixa no codigo:
    # provisionamento somente por configuracao segura do servidor
    # (arquivo protegido LLM_ADMIN_CONFIG_FILE, gerado pelo comando
    # local scripts/provision_admin.py, ou variaveis
    # LLM_ADMIN_EMAIL + LLM_ADMIN_PASSWORD_PBKDF2 no formato
    # salt_hex:iteracoes:hash_hex). Admin e de sistema/ferramentas:
    # nao le planilhas/respostas de clientes nem fura isolamento.
    ADMIN_SESSION_TTL_SECONDS = 4 * 60 * 60

    @staticmethod
    def _admin_config() -> dict | None:
        import json as _json
        path = (os.environ.get("LLM_ADMIN_CONFIG_FILE") or "").strip()
        if path:
            try:
                data = _json.loads(
                    Path(path).read_text(encoding="utf-8"))
                return {
                    "email": str(data["email"]).strip().lower(),
                    "salt": str(data["salt"]),
                    "iterations": int(data["iterations"]),
                    "password_hash": str(data["password_hash"]),
                }
            except (OSError, ValueError, KeyError, TypeError) as exc:
                raise AuthStoreUnavailable(
                    "configuracao de administrador malformada") from exc
        email = (os.environ.get("LLM_ADMIN_EMAIL") or "").strip().lower()
        encoded = (os.environ.get(
            "LLM_ADMIN_PASSWORD_PBKDF2") or "").strip()
        if not email and not encoded:
            return None
        parts = encoded.split(":")
        if not EMAIL_RE.match(email) or len(parts) != 3:
            raise AuthStoreUnavailable(
                "configuracao de administrador malformada")
        try:
            iterations = int(parts[1])
            bytes.fromhex(parts[0])
            bytes.fromhex(parts[2])
        except ValueError as exc:
            raise AuthStoreUnavailable(
                "configuracao de administrador malformada") from exc
        if iterations < 1_000:
            raise AuthStoreUnavailable(
                "configuracao de administrador malformada")
        return {"email": email, "salt": parts[0],
                "iterations": iterations, "password_hash": parts[2]}

    @staticmethod
    def _audit_locked(data: dict, action: str, now: int) -> None:
        # Auditoria sem senha, token ou dado de cliente.
        data["admin_audit"].append(
            {"action": action, "at": now, "role": "admin"})
        data["admin_audit"] = data["admin_audit"][-200:]

    def admin_login(self, email: str, password: str,
                    now: float | None = None) -> dict | None:
        config = self._admin_config()
        email = (email or "").strip().lower()
        password = password if isinstance(password, str) else ""
        created = int(now if now is not None else time.time())
        if config is None:
            _hash_password(password, b"\x00" * 16, _iterations())
            return None
        candidate = _hash_password(
            password, bytes.fromhex(config["salt"]),
            config["iterations"])
        if email != config["email"] or not hmac.compare_digest(
                candidate, config["password_hash"]):
            return None
        token = secrets.token_urlsafe(32)
        with _lock:
            data = self._load()
            data["admin_sessions"] = [
                s for s in data["admin_sessions"]
                if int(s.get("expires_at", 0)) > created]
            session = {
                "token_hash": _token_digest(token),
                "created_at": created,
                "expires_at": created + self.ADMIN_SESSION_TTL_SECONDS,
            }
            data["admin_sessions"].append(session)
            self._audit_locked(data, "admin_login", created)
            self._save(data)
        return {"role": "admin", "token": token,
                "expires_at": session["expires_at"]}

    def admin_session(self, token: str | None,
                      now: float | None = None) -> dict | None:
        if not token:
            return None
        current = int(now if now is not None else time.time())
        digest = _token_digest(token)
        with _lock:
            data = self._load()
            for session in data["admin_sessions"]:
                if hmac.compare_digest(
                        str(session.get("token_hash", "")), digest):
                    if int(session.get("expires_at", 0)) <= current:
                        return None
                    return {"role": "admin",
                            "expires_at": session.get("expires_at")}
        return None

    def admin_logout(self, token: str | None,
                     now: float | None = None) -> bool:
        if not token:
            return False
        current = int(now if now is not None else time.time())
        digest = _token_digest(token)
        with _lock:
            data = self._load()
            before = len(data["admin_sessions"])
            data["admin_sessions"] = [
                s for s in data["admin_sessions"]
                if not hmac.compare_digest(
                    str(s.get("token_hash", "")), digest)]
            if len(data["admin_sessions"]) == before:
                return False
            self._audit_locked(data, "admin_logout", current)
            self._save(data)
            return True

    def admin_tools_status(self, now: float | None = None) -> dict:
        """Ferramentas do dono: agregados, sem dado de cliente."""
        current = int(now if now is not None else time.time())
        with _lock:
            data = self._load()
            self._audit_locked(data, "admin_tools_status", current)
            self._save(data)
            demos = data.get("demos", {})
            return {
                "role": "admin",
                "accounts": len({u.get("account")
                                 for u in data["users"]}),
                "users": len(data["users"]),
                "demo_accounts": len(demos),
                "demo_active": sum(
                    1 for d in demos.values()
                    if int(d.get("expires_at", 0)) > current),
                "admin_sessions_active": sum(
                    1 for s in data["admin_sessions"]
                    if int(s.get("expires_at", 0)) > current),
                "audit_entries": len(data["admin_audit"]),
                "demo_limits": {
                    "days": DEMO_DAYS,
                    "uploads": DEMO_UPLOAD_LIMIT,
                    "questions": DEMO_QUESTION_LIMIT,
                    "max_file_bytes": DEMO_MAX_FILE_BYTES,
                    "access": DEMO_ACCESS_LIMIT,
                    "devices": DEMO_DEVICE_LIMIT,
                },
                "answer_history_requires": "paid_cloud",
                "client_data_access": False,
            }


    def admin_clients(self, query: str = "", limit: int = 50,
                      offset: int = 0,
                      now: float | None = None) -> dict:
        """Lista de clientes somente para o dono/administrador.

        Metadados minimos: nome, empresa, e-mail, tipo, plano/demo,
        datas, uso/limites e status. Nunca senha, hash, token,
        planilha ou resposta. Busca e literal (sem SQL nesta camada:
        persistencia JSON; onde houver SQL, consultas
        parametrizadas), com limites de tamanho e paginacao.
        Acesso auditado sem registrar o termo buscado.
        """
        query = str(query or "")
        if len(query) > 100:
            raise ValueError("busca acima do limite")
        limit = max(1, min(int(limit), 100))
        offset = max(0, int(offset))
        current = int(now if now is not None else time.time())
        needle = query.strip().casefold()
        with _lock:
            data = self._load()
            self._audit_locked(data, "admin_clients_list", current)
            self._save(data)
            clients = []
            for user in data["users"]:
                demo = self._demo_status(
                    data, user.get("account"), current)
                entry = {
                    "name": user.get("name", ""),
                    "company": user.get("company", ""),
                    "email": user.get("email", ""),
                    "account": user.get("account", ""),
                    "account_type": user.get("account_type", ""),
                    "plan": "demo" if demo else "legacy",
                    "status": (
                        "demo_active" if demo and demo["active"]
                        else "demo_expired" if demo else "legacy"),
                    "created_at": user.get("created_at"),
                    "email_verified": bool(
                        user.get("email_verified")),
                    "demo": demo,
                }
                if needle and needle not in " ".join(
                        str(entry[k]).casefold() for k in (
                            "name", "company", "email", "account")):
                    continue
                clients.append(entry)
            clients.sort(key=lambda e: (e["created_at"] or 0,
                                        e["email"]))
            total = len(clients)
            return {"clients": clients[offset:offset + limit],
                    "total": total, "limit": limit,
                    "offset": offset}

    # -- recuperacao de senha ---------------------------------------
    def request_password_reset(self, email: str,
                               now: float | None = None) -> dict | None:
        """Emite token de recuperacao ou None (generico).

        O chamador (API) responde identico exista ou nao o e-mail e
        entrega o token somente pelo canal configurado; o token em
        texto puro nunca e gravado, apenas o SHA-256 dele.
        """
        email = (email or "").strip().lower()
        ttl = password_reset_ttl_seconds()
        created = int(now if now is not None else time.time())
        # Custo equivalente nos dois caminhos (anti-enumeracao por
        # tempo), como no login: um PBKDF2 sempre e executado.
        _hash_password("", b"\x00" * 16, _iterations())
        token = secrets.token_urlsafe(32)
        with _lock:
            data = self._load()
            user = next(
                (u for u in data["users"] if u.get("email") == email),
                None)
            if user is None or not EMAIL_RE.match(email):
                return None
            # Novo token invalida os anteriores do mesmo usuario e
            # limpa expirados de todos.
            data["password_resets"] = [
                r for r in data["password_resets"]
                if r.get("user_id") != user["id"]
                and int(r.get("expires_at", 0)) > created]
            record = {
                "token_hash": _token_digest(token),
                "user_id": user["id"],
                "created_at": created,
                "expires_at": created + ttl,
            }
            data["password_resets"].append(record)
            self._save(data)
            return {"email": user["email"], "token": token,
                    "expires_at": record["expires_at"]}

    def cancel_password_reset(self, token: str | None) -> bool:
        """Invalida um token (ex.: falha de entrega)."""
        if not token:
            return False
        digest = _token_digest(token)
        with _lock:
            data = self._load()
            before = len(data["password_resets"])
            data["password_resets"] = [
                r for r in data["password_resets"]
                if not hmac.compare_digest(
                    str(r.get("token_hash", "")), digest)]
            if len(data["password_resets"]) == before:
                return False
            self._save(data)
            return True

    def reset_password(self, token: str, new_password: str,
                       now: float | None = None) -> bool:
        """Troca a senha com token valido; False generico se nao.

        Sucesso revoga todas as sessoes e todos os tokens de
        recuperacao pendentes do usuario. Senha fora do tamanho
        levanta ValueError sem consumir o token.
        """
        if not isinstance(new_password, str) or not (
                MIN_PASSWORD_LEN <= len(new_password)
                <= MAX_PASSWORD_LEN):
            raise ValueError(
                f"senha deve ter entre {MIN_PASSWORD_LEN} e "
                f"{MAX_PASSWORD_LEN} caracteres")
        if not token or not isinstance(token, str):
            return False
        current = int(now if now is not None else time.time())
        digest = _token_digest(token)
        iterations = _iterations()
        with _lock:
            data = self._load()
            record = next(
                (r for r in data["password_resets"]
                 if hmac.compare_digest(
                     str(r.get("token_hash", "")), digest)),
                None)
            if record is None or int(
                    record.get("expires_at", 0)) <= current:
                return False
            user = next(
                (u for u in data["users"]
                 if u.get("id") == record.get("user_id")),
                None)
            if user is None:
                return False
            salt = secrets.token_bytes(16)
            user["salt"] = salt.hex()
            user["password_hash"] = _hash_password(
                new_password, salt, iterations)
            user["iterations"] = iterations
            data["sessions"] = [
                s for s in data["sessions"]
                if s.get("user_id") != user["id"]]
            data["password_resets"] = [
                r for r in data["password_resets"]
                if r.get("user_id") != user["id"]]
            self._save(data)
            return True


    # -- verificacao de e-mail --------------------------------------
    def request_email_verification(
            self, email: str,
            now: float | None = None) -> dict | None:
        """Emite token de verificacao ou None (generico).

        None cobre e-mail inexistente, formato invalido e usuario
        ja verificado, sem distinguir os casos para o chamador.
        O token em texto puro nunca e gravado, apenas o SHA-256.
        """
        email = (email or "").strip().lower()
        ttl = email_verification_ttl_seconds()
        created = int(now if now is not None else time.time())
        # Custo equivalente nos caminhos (anti-enumeracao por tempo).
        _hash_password("", b"\x00" * 16, _iterations())
        token = secrets.token_urlsafe(32)
        with _lock:
            data = self._load()
            user = next(
                (u for u in data["users"] if u.get("email") == email),
                None)
            if user is None or not EMAIL_RE.match(email) or user.get(
                    "email_verified"):
                return None
            data["email_verifications"] = [
                r for r in data["email_verifications"]
                if r.get("user_id") != user["id"]
                and int(r.get("expires_at", 0)) > created]
            record = {
                "token_hash": _token_digest(token),
                "user_id": user["id"],
                "created_at": created,
                "expires_at": created + ttl,
            }
            data["email_verifications"].append(record)
            self._save(data)
            return {"email": user["email"], "token": token,
                    "expires_at": record["expires_at"]}

    def cancel_email_verification(self, token: str | None) -> bool:
        """Invalida um token (ex.: falha de entrega)."""
        if not token:
            return False
        digest = _token_digest(token)
        with _lock:
            data = self._load()
            before = len(data["email_verifications"])
            data["email_verifications"] = [
                r for r in data["email_verifications"]
                if not hmac.compare_digest(
                    str(r.get("token_hash", "")), digest)]
            if len(data["email_verifications"]) == before:
                return False
            self._save(data)
            return True

    def verify_email(self, token: str,
                     now: float | None = None) -> bool:
        """Verifica o e-mail com token valido; False generico se nao.

        Sucesso marca o usuario como verificado e remove todos os
        tokens pendentes dele (uso unico).
        """
        if not token or not isinstance(token, str):
            return False
        current = int(now if now is not None else time.time())
        digest = _token_digest(token)
        with _lock:
            data = self._load()
            record = next(
                (r for r in data["email_verifications"]
                 if hmac.compare_digest(
                     str(r.get("token_hash", "")), digest)),
                None)
            if record is None or int(
                    record.get("expires_at", 0)) <= current:
                return False
            user = next(
                (u for u in data["users"]
                 if u.get("id") == record.get("user_id")),
                None)
            if user is None:
                return False
            user["email_verified"] = True
            user["email_verified_at"] = current
            data["email_verifications"] = [
                r for r in data["email_verifications"]
                if r.get("user_id") != user["id"]]
            self._save(data)
            return True
