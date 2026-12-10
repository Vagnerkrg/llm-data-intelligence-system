"""Tests for the user / single-account model (issue #194)."""

import pytest

from src.accounts import (
    Account,
    AccountContext,
    DuplicateAccountError,
    DuplicateEmailError,
    DuplicateMembershipError,
    InMemoryAccountRepository,
    Membership,
    MembershipRole,
    User,
    normalize_email,
)


def make_repo_with_owner():
    repo = InMemoryAccountRepository()
    owner = repo.add_user(User(email="Dono@Exemplo.com", display_name=" Dono "))
    account = repo.add_account(Account(owner_id=owner.id, name="Minha conta"))
    return repo, owner, account


def test_email_is_normalized_and_validated():
    assert normalize_email("  Ana@Exemplo.COM ") == "ana@exemplo.com"
    with pytest.raises(ValueError):
        normalize_email("sem-arroba")
    with pytest.raises(ValueError):
        User(email="invalido")


def test_single_account_carries_personal_and_corporate_contexts():
    _, _, account = make_repo_with_owner()
    assert account.has_context(AccountContext.PERSONAL)
    assert account.has_context(AccountContext.CORPORATE)


def test_account_requires_at_least_one_context():
    with pytest.raises(ValueError):
        Account(owner_id="u1", contexts=frozenset())


def test_duplicate_email_is_rejected_case_insensitively():
    repo, _, _ = make_repo_with_owner()
    with pytest.raises(DuplicateEmailError):
        repo.add_user(User(email="dono@exemplo.com"))


def test_owner_has_exactly_one_account():
    repo, owner, _ = make_repo_with_owner()
    with pytest.raises(DuplicateAccountError):
        repo.add_account(Account(owner_id=owner.id))


def test_creating_account_creates_owner_membership():
    repo, owner, account = make_repo_with_owner()
    memberships = repo.memberships_for_account(account.id)
    assert len(memberships) == 1
    assert memberships[0].user_id == owner.id
    assert memberships[0].role is MembershipRole.OWNER


def test_member_can_join_once():
    repo, _, account = make_repo_with_owner()
    member = repo.add_user(User(email="membro@exemplo.com"))
    repo.add_membership(Membership(account_id=account.id, user_id=member.id))
    assert len(repo.memberships_for_user(member.id)) == 1
    with pytest.raises(DuplicateMembershipError):
        repo.add_membership(Membership(account_id=account.id, user_id=member.id))


def test_lookup_by_email_and_owner():
    repo, owner, account = make_repo_with_owner()
    assert repo.get_user_by_email("DONO@exemplo.com") == owner
    assert repo.get_account_for_owner(owner.id) == account
    assert repo.get_user_by_email("ninguem@exemplo.com") is None


def test_unknown_owner_or_account_is_rejected():
    repo = InMemoryAccountRepository()
    with pytest.raises(ValueError):
        repo.add_account(Account(owner_id="fantasma"))
