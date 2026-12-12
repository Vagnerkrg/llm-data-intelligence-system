"""Testes da issue #196: sessões/tokens por usuário e revogação."""

from datetime import datetime, timedelta, timezone

import pytest

from src.accounts.sessions import SessionError, SessionService


@pytest.fixture()
def sessions() -> SessionService:
    return SessionService(ttl=timedelta(hours=1))


def test_create_and_authenticate(sessions):
    token, session = sessions.create_session("user-1")
    assert token
    assert sessions.authenticate(token).id == session.id
    assert sessions.authenticate(token).user_id == "user-1"


def test_unknown_and_empty_token_rejected(sessions):
    with pytest.raises(SessionError):
        sessions.authenticate("token-que-nao-existe")
    with pytest.raises(SessionError):
        sessions.authenticate("")


def test_expired_session_rejected_and_removed(sessions):
    start = datetime.now(timezone.utc)
    token, _ = sessions.create_session("user-1", now=start)
    later = start + timedelta(hours=2)
    with pytest.raises(SessionError):
        sessions.authenticate(token, now=later)
    assert sessions.list_active("user-1", now=start) == []


def test_revoke_single_session_logout(sessions):
    token_a, _ = sessions.create_session("user-1")
    token_b, _ = sessions.create_session("user-1")
    assert sessions.revoke(token_a) is True
    assert sessions.revoke(token_a) is False  # já revogada
    with pytest.raises(SessionError):
        sessions.authenticate(token_a)
    assert sessions.authenticate(token_b).user_id == "user-1"


def test_revoke_all_for_user_only_affects_that_user(sessions):
    token_1, _ = sessions.create_session("user-1")
    token_2, _ = sessions.create_session("user-1")
    token_other, _ = sessions.create_session("user-2")
    assert sessions.revoke_all_for_user("user-1") == 2
    for token in (token_1, token_2):
        with pytest.raises(SessionError):
            sessions.authenticate(token)
    assert sessions.authenticate(token_other).user_id == "user-2"
    assert sessions.revoke_all_for_user("user-1") == 0


def test_list_active_per_user(sessions):
    sessions.create_session("user-1")
    sessions.create_session("user-1")
    sessions.create_session("user-2")
    assert len(sessions.list_active("user-1")) == 2
    assert len(sessions.list_active("user-2")) == 1
    assert sessions.list_active("ninguem") == []


def test_tokens_are_unique_per_session(sessions):
    tokens = {sessions.create_session("user-1")[0] for _ in range(5)}
    assert len(tokens) == 5


def test_invalid_ttl_rejected():
    with pytest.raises(ValueError):
        SessionService(ttl=timedelta(0))
