"""Testes da issue #195: cadastro, login e recuperação de senha."""

from datetime import datetime, timedelta, timezone

import pytest

from src.accounts.auth import AuthError, AuthService
from src.accounts.repository import (
    DuplicateEmailError,
    InMemoryAccountRepository,
)


@pytest.fixture()
def auth() -> AuthService:
    return AuthService(InMemoryAccountRepository())


def test_register_creates_user_and_single_account(auth):
    user, account = auth.register("Ana@Example.com", "senha-forte-1", "Ana")
    assert user.email == "ana@example.com"
    assert account.owner_id == user.id


def test_register_rejects_short_password_and_duplicate_email(auth):
    with pytest.raises(AuthError):
        auth.register("ana@example.com", "curta")
    auth.register("ana@example.com", "senha-forte-1")
    with pytest.raises(DuplicateEmailError):
        auth.register("ANA@example.com", "outra-senha-1")


def test_login_success_and_wrong_password(auth):
    user, _ = auth.register("ana@example.com", "senha-forte-1")
    assert auth.login("ana@example.com", "senha-forte-1").id == user.id
    with pytest.raises(AuthError):
        auth.login("ana@example.com", "senha-errada-1")
    with pytest.raises(AuthError):  # e-mail desconhecido: mesma recusa
        auth.login("ninguem@example.com", "senha-forte-1")


def test_password_reset_flow_single_use(auth):
    auth.register("ana@example.com", "senha-forte-1")
    token = auth.request_password_reset("ana@example.com")
    assert token
    auth.reset_password(token, "nova-senha-123")
    assert auth.login("ana@example.com", "nova-senha-123")
    with pytest.raises(AuthError):  # token consumido
        auth.reset_password(token, "outra-senha-123")
    with pytest.raises(AuthError):  # senha antiga não vale mais
        auth.login("ana@example.com", "senha-forte-1")


def test_password_reset_unknown_email_and_expired_token(auth):
    assert auth.request_password_reset("ninguem@example.com") is None
    auth.register("ana@example.com", "senha-forte-1")
    past = datetime.now(timezone.utc) - timedelta(hours=2)
    token = auth.request_password_reset("ana@example.com", now=past)
    with pytest.raises(AuthError):
        auth.reset_password(token, "nova-senha-123")
