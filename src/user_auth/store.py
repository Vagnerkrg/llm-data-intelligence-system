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


class AuthStoreUnavailable(Exception):
    """Armazenamento/configuracao indisponivel: falhar fechado."""


class DuplicateUser(Exception):
    """Cadastro duplicado (mensagem generica na API)."""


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
                    "email_verifications": []}
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise AuthStoreUnavailable("armazenamento ilegivel") from exc
        if not isinstance(data, dict) or not isinstance(
                data.get("users"), list) or not isinstance(
                data.get("sessions"), list):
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
    def register(self, account: str, email: str, password: str) -> dict:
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
        iterations = _iterations()
        salt = secrets.token_bytes(16)
        user = {
            "id": uuid.uuid4().hex,
            "account": account,
            "email": email,
            "salt": salt.hex(),
            "password_hash": _hash_password(password, salt, iterations),
            "iterations": iterations,
            "created_at": int(time.time()),
            "email_verified": False,
            "email_verified_at": None,
        }
        with _lock:
            data = self._load()
            if any(u.get("email") == email for u in data["users"]):
                raise DuplicateUser(email)
            data["users"].append(user)
            self._save(data)
        return {"id": user["id"], "account": account, "email": email,
                "email_verified": False}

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
