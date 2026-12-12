"""Context permissions over a read-only scope (issue #199, Fase 2).

The single account carries personal and corporate contexts. Rules:
- the owner may read and write in both contexts of their account;
- a corporate member is read-only: may read the corporate context,
  never write, and never touch the personal context;
- non-members and disabled users are denied everything;
- a context the account does not carry is denied for everyone.

Standard library only, provider-neutral, no secret material.
"""

from __future__ import annotations

from enum import Enum

from src.accounts.models import (
    Account,
    AccountContext,
    Membership,
    MembershipRole,
    User,
)


class Action(str, Enum):
    READ = "read"
    WRITE = "write"


class AccountPermissionError(Exception):
    """Base error for permission checks."""


class PermissionDeniedError(AccountPermissionError):
    """Raised when an action is not allowed in a context."""


def can(
    user: User,
    account: Account,
    membership: Membership | None,
    context: AccountContext,
    action: Action,
) -> bool:
    """Return True when ``user`` may perform ``action`` in ``context``."""
    context = AccountContext(context)
    action = Action(action)
    if not user.is_active:
        return False
    if not account.has_context(context):
        return False
    if membership is None:
        return False
    if membership.account_id != account.id or membership.user_id != user.id:
        return False
    if membership.role is MembershipRole.OWNER:
        return account.owner_id == user.id
    # Corporate members are read-only and corporate-only.
    return context is AccountContext.CORPORATE and action is Action.READ


def require(
    user: User,
    account: Account,
    membership: Membership | None,
    context: AccountContext,
    action: Action,
) -> None:
    """Raise PermissionDeniedError unless the action is allowed."""
    if not can(user, account, membership, context, action):
        raise PermissionDeniedError(
            f"{action.value} denied in {AccountContext(context).value} context"
        )


def allowed_contexts(
    user: User, account: Account, membership: Membership | None
) -> frozenset[AccountContext]:
    """Contexts the user may at least read."""
    return frozenset(
        c for c in AccountContext if can(user, account, membership, c, Action.READ)
    )
