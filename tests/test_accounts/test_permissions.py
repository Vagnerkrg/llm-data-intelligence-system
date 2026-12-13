"""Tests for context permissions (issue #199)."""

import pytest

from src.accounts.models import (
    Account,
    AccountContext,
    Membership,
    MembershipRole,
    User,
    UserStatus,
)
from src.accounts.permissions import (
    Action,
    PermissionDeniedError,
    allowed_contexts,
    can,
    require,
)


def _setup():
    owner = User(email="owner@example.com")
    account = Account(owner_id=owner.id)
    owner_membership = Membership(
        account_id=account.id, user_id=owner.id, role=MembershipRole.OWNER
    )
    member = User(email="member@example.com")
    member_membership = Membership(account_id=account.id, user_id=member.id)
    return owner, account, owner_membership, member, member_membership


def test_owner_reads_and_writes_both_contexts():
    owner, account, membership, _, _ = _setup()
    for context in AccountContext:
        assert can(owner, account, membership, context, Action.READ)
        assert can(owner, account, membership, context, Action.WRITE)


def test_member_is_read_only_corporate():
    _, account, _, member, membership = _setup()
    assert can(member, account, membership, AccountContext.CORPORATE, Action.READ)
    assert not can(member, account, membership, AccountContext.CORPORATE, Action.WRITE)


def test_member_never_touches_personal_context():
    _, account, _, member, membership = _setup()
    assert not can(member, account, membership, AccountContext.PERSONAL, Action.READ)
    assert not can(member, account, membership, AccountContext.PERSONAL, Action.WRITE)


def test_non_member_and_mismatched_membership_denied():
    owner, account, _, member, membership = _setup()
    assert not can(member, account, None, AccountContext.CORPORATE, Action.READ)
    assert not can(owner, account, membership, AccountContext.CORPORATE, Action.READ)


def test_disabled_user_denied():
    owner, account, membership, _, _ = _setup()
    disabled = User(email=owner.email, status=UserStatus.DISABLED, id=owner.id)
    assert not can(disabled, account, membership, AccountContext.PERSONAL, Action.READ)


def test_context_not_carried_by_account_denied():
    owner = User(email="owner@example.com")
    account = Account(
        owner_id=owner.id, contexts=frozenset({AccountContext.PERSONAL})
    )
    membership = Membership(
        account_id=account.id, user_id=owner.id, role=MembershipRole.OWNER
    )
    assert not can(owner, account, membership, AccountContext.CORPORATE, Action.READ)


def test_require_raises_and_allowed_contexts():
    owner, account, owner_membership, member, member_membership = _setup()
    require(member, account, member_membership, AccountContext.CORPORATE, Action.READ)
    with pytest.raises(PermissionDeniedError):
        require(member, account, member_membership, AccountContext.CORPORATE, Action.WRITE)
    assert allowed_contexts(owner, account, owner_membership) == frozenset(AccountContext)
    assert allowed_contexts(member, account, member_membership) == frozenset(
        {AccountContext.CORPORATE}
    )
