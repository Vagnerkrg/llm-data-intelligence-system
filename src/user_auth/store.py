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
            return {"users": [], "sessions": []}
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise AuthStoreUnavailable("armazenamento ilegivel") from exc
        if not isinstance(data, dict) or not isinstance(
                data.get("users"), list) or not isinstance(
                data.get("sessions"), list):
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
        }
        with _lock:
            data = self._load()
            if any(u.get("email") == email for u in data["users"]):
                raise DuplicateUser(email)
            data["users"].append(user)
            self._save(data)
        return {"id": user["id"], "account": account, "email": email}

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
                    return {
                        "id": session.get("user_id"),
                        "account": session.get("account"),
                        "email": session.get("email"),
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
