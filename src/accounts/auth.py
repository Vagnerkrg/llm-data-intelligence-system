"""Cadastro, login com senha e recuperação de senha (issue #195).

Standard library only, provider-neutral: senhas com PBKDF2-HMAC-SHA256
(salt aleatório por usuário), comparação em tempo constante e tokens de
recuperação guardados apenas como hash, com validade e uso único.
O envio do e-mail de recuperação é responsabilidade do chamador (o
token em claro só existe no retorno de ``request_password_reset``).
Sessões/planos são issues seguintes (#196-#199).
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from src.accounts.models import Account, User, normalize_email
from src.accounts.repository import InMemoryAccountRepository

_PBKDF2_ITERATIONS = 600_000
_MIN_PASSWORD_LENGTH = 8
_RESET_TOKEN_TTL = timedelta(hours=1)


class AuthError(ValueError):
    """Credenciais inválidas ou operação de auth recusada."""


def _hash_password(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode(), salt, _PBKDF2_ITERATIONS
    )


def _validate_password(password: str) -> None:
    if not isinstance(password, str) or len(password) < _MIN_PASSWORD_LENGTH:
        raise AuthError(
            f"password must have at least {_MIN_PASSWORD_LENGTH} characters"
        )


@dataclass
class _Credential:
    salt: bytes
    password_hash: bytes


@dataclass
class _ResetToken:
    user_id: str
    token_hash: str
    expires_at: datetime


class AuthService:
    """Cadastro/login/recuperação sobre o repositório de contas (#194)."""

    def __init__(self, repository: InMemoryAccountRepository) -> None:
        self._repo = repository
        self._credentials: dict[str, _Credential] = {}
        self._reset_tokens: dict[str, _ResetToken] = {}

    # -- cadastro ------------------------------------------------------
    def register(
        self, email: str, password: str, display_name: str = ""
    ) -> tuple[User, Account]:
        """Cria usuário + conta única (pessoal + corporativo)."""
        _validate_password(password)
        user = self._repo.add_user(
            User(email=normalize_email(email), display_name=display_name)
        )
        salt = secrets.token_bytes(16)
        self._credentials[user.id] = _Credential(
            salt=salt, password_hash=_hash_password(password, salt)
        )
        account = self._repo.add_account(Account(owner_id=user.id))
        return user, account

    # -- login ---------------------------------------------------------
    def login(self, email: str, password: str) -> User:
        """Retorna o usuário se e-mail/senha conferem; senão AuthError.

        A mesma mensagem cobre e-mail desconhecido e senha errada, para
        não revelar quais e-mails estão cadastrados.
        """
        try:
            user = self._repo.get_user_by_email(email)
        except ValueError:
            user = None
        credential = self._credentials.get(user.id) if user else None
        if user is None or credential is None or not user.is_active:
            raise AuthError("invalid email or password")
        candidate = _hash_password(password, credential.salt)
        if not hmac.compare_digest(candidate, credential.password_hash):
            raise AuthError("invalid email or password")
        return user

    # -- recuperação de senha ------------------------------------------
    def request_password_reset(
        self, email: str, *, now: datetime | None = None
    ) -> str | None:
        """Gera token de recuperação (uso único, 1h) ou None.

        Retorna None para e-mail desconhecido, sem revelar cadastro;
        o chamador decide como entregar o token (e-mail etc.).
        """
        try:
            user = self._repo.get_user_by_email(email)
        except ValueError:
            return None
        if user is None:
            return None
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        self._reset_tokens[token_hash] = _ResetToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=(now or datetime.now(timezone.utc)) + _RESET_TOKEN_TTL,
        )
        return token

    def reset_password(
        self, token: str, new_password: str, *, now: datetime | None = None
    ) -> User:
        """Troca a senha usando um token válido; o token é consumido."""
        _validate_password(new_password)
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        record = self._reset_tokens.pop(token_hash, None)
        if record is None:
            raise AuthError("invalid or expired reset token")
        if (now or datetime.now(timezone.utc)) > record.expires_at:
            raise AuthError("invalid or expired reset token")
        user = self._repo.get_user(record.user_id)
        if user is None:
            raise AuthError("invalid or expired reset token")
        salt = secrets.token_bytes(16)
        self._credentials[user.id] = _Credential(
            salt=salt, password_hash=_hash_password(new_password, salt)
        )
        return user
