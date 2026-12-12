"""Sessões/tokens por usuário e revogação (issue #196).

Standard library only, provider-neutral: o token de sessão é opaco e
aleatório (``secrets.token_urlsafe``) e só o hash SHA-256 dele é
guardado — o valor em claro só existe no retorno de ``create_session``,
mesmo padrão do token de recuperação da issue #195. Sessões têm
validade configurável e podem ser revogadas uma a uma (logout) ou
todas de uma vez (ex.: troca de senha / dispositivo perdido).
Persistência e integração com a API são passos seguintes.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

_DEFAULT_TTL = timedelta(days=7)


class SessionError(ValueError):
    """Token de sessão inválido, expirado ou revogado."""


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass(frozen=True)
class Session:
    """Uma sessão ativa de um usuário (sem o token em claro)."""

    user_id: str
    created_at: datetime
    expires_at: datetime
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    def __post_init__(self) -> None:
        if not self.user_id:
            raise ValueError("user_id is required")
        for moment in (self.created_at, self.expires_at):
            if moment.tzinfo is None:
                raise ValueError("session timestamps must be timezone-aware")
        if self.expires_at <= self.created_at:
            raise ValueError("expires_at must be after created_at")

    def is_expired(self, now: datetime) -> bool:
        return now >= self.expires_at


class SessionService:
    """Emissão, validação e revogação de sessões por usuário."""

    def __init__(self, ttl: timedelta = _DEFAULT_TTL) -> None:
        if ttl <= timedelta(0):
            raise ValueError("ttl must be positive")
        self._ttl = ttl
        self._sessions: dict[str, Session] = {}  # token_hash -> Session

    def create_session(
        self, user_id: str, *, now: datetime | None = None
    ) -> tuple[str, Session]:
        """Cria sessão e retorna (token em claro, Session).

        O token em claro é devolvido uma única vez; internamente só o
        hash é guardado.
        """
        moment = now or datetime.now(timezone.utc)
        token = secrets.token_urlsafe(32)
        session = Session(
            user_id=user_id,
            created_at=moment,
            expires_at=moment + self._ttl,
        )
        self._sessions[_hash_token(token)] = session
        return token, session

    def authenticate(
        self, token: str, *, now: datetime | None = None
    ) -> Session:
        """Retorna a sessão do token ou levanta SessionError.

        Token desconhecido, revogado e expirado recebem a mesma
        recusa; sessão expirada é removida na validação.
        """
        if not isinstance(token, str) or not token:
            raise SessionError("invalid or expired session token")
        token_hash = _hash_token(token)
        session = self._sessions.get(token_hash)
        if session is None:
            raise SessionError("invalid or expired session token")
        if session.is_expired(now or datetime.now(timezone.utc)):
            del self._sessions[token_hash]
            raise SessionError("invalid or expired session token")
        return session

    def revoke(self, token: str) -> bool:
        """Revoga uma sessão (logout). True se ela existia."""
        if not isinstance(token, str) or not token:
            return False
        return self._sessions.pop(_hash_token(token), None) is not None

    def revoke_all_for_user(self, user_id: str) -> int:
        """Revoga todas as sessões do usuário; retorna quantas eram."""
        hashes = [
            token_hash
            for token_hash, session in self._sessions.items()
            if session.user_id == user_id
        ]
        for token_hash in hashes:
            del self._sessions[token_hash]
        return len(hashes)

    def list_active(
        self, user_id: str, *, now: datetime | None = None
    ) -> list[Session]:
        """Sessões não expiradas do usuário, da mais antiga à mais nova."""
        moment = now or datetime.now(timezone.utc)
        active = [
            session
            for session in self._sessions.values()
            if session.user_id == user_id and not session.is_expired(moment)
        ]
        return sorted(active, key=lambda session: session.created_at)
