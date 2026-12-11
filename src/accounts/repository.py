"""In-memory repository for users/accounts (issue #194).

Persistence (SQLite/Postgres) is a later step; this repository fixes
the invariants the product relies on:

- e-mail is unique, case-insensitively;
- one account per owner (conta única pessoal + corporativo);
- creating an account also creates the owner's membership;
- a user joins an account at most once.
"""

from __future__ import annotations

from src.accounts.models import (
    Account,
    Membership,
    MembershipRole,
    User,
    normalize_email,
)


class DuplicateEmailError(ValueError):
    """Raised when a user e-mail is already registered."""


class DuplicateAccountError(ValueError):
    """Raised when the owner already has their single account."""


class DuplicateMembershipError(ValueError):
    """Raised when the user already belongs to the account."""


class InMemoryAccountRepository:
    def __init__(self) -> None:
        self._users: dict[str, User] = {}
        self._user_ids_by_email: dict[str, str] = {}
        self._accounts: dict[str, Account] = {}
        self._account_ids_by_owner: dict[str, str] = {}
        self._memberships: dict[str, Membership] = {}

    # -- users ---------------------------------------------------------
    def add_user(self, user: User) -> User:
        if user.email in self._user_ids_by_email:
            raise DuplicateEmailError(user.email)
        self._users[user.id] = user
        self._user_ids_by_email[user.email] = user.id
        return user

    def get_user(self, user_id: str) -> User | None:
        return self._users.get(user_id)

    def get_user_by_email(self, email: str) -> User | None:
        user_id = self._user_ids_by_email.get(normalize_email(email))
        return self._users.get(user_id) if user_id else None

    # -- accounts ------------------------------------------------------
    def add_account(self, account: Account) -> Account:
        if account.owner_id not in self._users:
            raise ValueError(f"unknown owner: {account.owner_id}")
        if account.owner_id in self._account_ids_by_owner:
            raise DuplicateAccountError(account.owner_id)
        self._accounts[account.id] = account
        self._account_ids_by_owner[account.owner_id] = account.id
        self.add_membership(
            Membership(
                account_id=account.id,
                user_id=account.owner_id,
                role=MembershipRole.OWNER,
            )
        )
        return account

    def get_account(self, account_id: str) -> Account | None:
        return self._accounts.get(account_id)

    def get_account_for_owner(self, owner_id: str) -> Account | None:
        account_id = self._account_ids_by_owner.get(owner_id)
        return self._accounts.get(account_id) if account_id else None

    # -- memberships ---------------------------------------------------
    def add_membership(self, membership: Membership) -> Membership:
        if membership.account_id not in self._accounts:
            raise ValueError(f"unknown account: {membership.account_id}")
        if membership.user_id not in self._users:
            raise ValueError(f"unknown user: {membership.user_id}")
        for existing in self._memberships.values():
            if (
                existing.account_id == membership.account_id
                and existing.user_id == membership.user_id
            ):
                raise DuplicateMembershipError(membership.user_id)
        self._memberships[membership.id] = membership
        return membership

    def memberships_for_account(self, account_id: str) -> list[Membership]:
        return [m for m in self._memberships.values() if m.account_id == account_id]

    def memberships_for_user(self, user_id: str) -> list[Membership]:
        return [m for m in self._memberships.values() if m.user_id == user_id]
