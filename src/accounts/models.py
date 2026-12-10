"""User and single-account model (issue #194, Fase 2 do app SaaS).

One user owns one account. The same account carries both contexts —
personal and corporate — so the owner uses a single login for personal
use and for the company, per the approved product plan. Corporate
members join the same account through memberships; plans, limits and
credentials are later issues (#195-#199) and are deliberately absent
here. The current API-key auth stays as the technical mechanism until
user sessions land.

Standard library only, provider-neutral: no paid service, no secret
material is stored by this model.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class AccountContext(str, Enum):
    """Usage context carried by a single account."""

    PERSONAL = "personal"
    CORPORATE = "corporate"


class MembershipRole(str, Enum):
    OWNER = "owner"
    MEMBER = "member"


class UserStatus(str, Enum):
    ACTIVE = "active"
    DISABLED = "disabled"


def _new_id() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(timezone.utc)


def normalize_email(email: str) -> str:
    """Return the canonical form of an e-mail or raise ValueError."""
    if not isinstance(email, str):
        raise ValueError("email must be a string")
    normalized = email.strip().lower()
    if not _EMAIL_RE.match(normalized):
        raise ValueError(f"invalid email: {email!r}")
    return normalized


@dataclass(frozen=True)
class User:
    """A person who can sign in. Credentials arrive in issue #195."""

    email: str
    display_name: str = ""
    status: UserStatus = UserStatus.ACTIVE
    id: str = field(default_factory=_new_id)
    created_at: datetime = field(default_factory=_now)

    def __post_init__(self) -> None:
        object.__setattr__(self, "email", normalize_email(self.email))
        object.__setattr__(self, "display_name", self.display_name.strip())
        if self.created_at.tzinfo is None:
            raise ValueError("created_at must be timezone-aware")

    @property
    def is_active(self) -> bool:
        return self.status is UserStatus.ACTIVE


@dataclass(frozen=True)
class Account:
    """The single account owned by one user, personal + corporate."""

    owner_id: str
    name: str = ""
    contexts: frozenset[AccountContext] = frozenset(
        {AccountContext.PERSONAL, AccountContext.CORPORATE}
    )
    id: str = field(default_factory=_new_id)
    created_at: datetime = field(default_factory=_now)

    def __post_init__(self) -> None:
        if not self.owner_id:
            raise ValueError("owner_id is required")
        contexts = frozenset(AccountContext(c) for c in self.contexts)
        if not contexts:
            raise ValueError("an account needs at least one context")
        object.__setattr__(self, "contexts", contexts)
        object.__setattr__(self, "name", self.name.strip())
        if self.created_at.tzinfo is None:
            raise ValueError("created_at must be timezone-aware")

    def has_context(self, context: AccountContext) -> bool:
        return AccountContext(context) in self.contexts


@dataclass(frozen=True)
class Membership:
    """Link between a user and an account, with a role."""

    account_id: str
    user_id: str
    role: MembershipRole = MembershipRole.MEMBER
    id: str = field(default_factory=_new_id)
    created_at: datetime = field(default_factory=_now)

    def __post_init__(self) -> None:
        if not self.account_id or not self.user_id:
            raise ValueError("account_id and user_id are required")
        object.__setattr__(self, "role", MembershipRole(self.role))
        if self.created_at.tzinfo is None:
            raise ValueError("created_at must be timezone-aware")
