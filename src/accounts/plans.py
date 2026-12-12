"""Plans and per-account usage quotas (issue #197, Fase 2 do app SaaS).

A plan caps three dimensions per account: how many active files, how
large each file may be, and how many questions per calendar month.
Quota checks are pure decisions over in-memory counters; persistence,
billing and the API/PWA integration are later issues (#198+).

The numeric limits below are the starting proposal from the product
preparation (free tier deliberately small, paid tiers by usage quota).
They are configuration, not pricing: final values and prices in reais
are only fixed after real-usage validation, per the approved plan.
A limit of ``None`` means unlimited for that dimension.

Standard library only, provider-neutral: no paid service and no secret
material is stored here.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

_MB = 1024 * 1024


class QuotaError(Exception):
    """Base error for plan/quota decisions."""


class QuotaExceededError(QuotaError):
    """Raised when an action would exceed the account's plan quota."""

    def __init__(self, dimension: str, limit: int, used: int) -> None:
        super().__init__(
            f"quota exceeded for {dimension}: limit={limit}, used={used}"
        )
        self.dimension = dimension
        self.limit = limit
        self.used = used


class UnknownPlanError(QuotaError):
    """Raised when a plan name is not in the catalog."""


@dataclass(frozen=True)
class Plan:
    """Usage caps for one subscription tier (``None`` = unlimited)."""

    name: str
    max_active_files: int | None
    max_file_bytes: int | None
    max_questions_per_month: int | None
    retention_days: int | None = None

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("plan name must not be empty")
        for label, value in (
            ("max_active_files", self.max_active_files),
            ("max_file_bytes", self.max_file_bytes),
            ("max_questions_per_month", self.max_questions_per_month),
            ("retention_days", self.retention_days),
        ):
            if value is not None and value <= 0:
                raise ValueError(f"{label} must be positive or None")


# Starting proposal from preparacao-app-saas.md — configuration, not
# final pricing. Free stays deliberately small; paid tiers scale by quota.
DEFAULT_PLANS: dict[str, Plan] = {
    "basic": Plan(
        name="basic",
        max_active_files=3,
        max_file_bytes=5 * _MB,
        max_questions_per_month=50,
        retention_days=7,
    ),
    "personal": Plan(
        name="personal",
        max_active_files=30,
        max_file_bytes=50 * _MB,
        max_questions_per_month=1000,
        retention_days=90,
    ),
    "professional": Plan(
        name="professional",
        max_active_files=None,
        max_file_bytes=100 * _MB,
        max_questions_per_month=None,
        retention_days=None,
    ),
}

DEFAULT_PLAN_NAME = "basic"


@dataclass
class _AccountUsage:
    plan_name: str = DEFAULT_PLAN_NAME
    active_files: dict[str, int] = field(default_factory=dict)
    questions_period: str = ""
    questions_used: int = 0


def _period(now: datetime) -> str:
    return now.strftime("%Y-%m")


class QuotaService:
    """In-memory plan assignment and quota enforcement per account."""

    def __init__(self, plans: dict[str, Plan] | None = None) -> None:
        self._plans = dict(plans or DEFAULT_PLANS)
        if DEFAULT_PLAN_NAME not in self._plans:
            raise ValueError(f"catalog must contain {DEFAULT_PLAN_NAME!r}")
        self._usage: dict[str, _AccountUsage] = {}

    # -- plan assignment -------------------------------------------------
    def _account(self, account_id: str) -> _AccountUsage:
        if not account_id:
            raise ValueError("account_id must not be empty")
        return self._usage.setdefault(account_id, _AccountUsage())

    def plan_for(self, account_id: str) -> Plan:
        return self._plans[self._account(account_id).plan_name]

    def assign_plan(self, account_id: str, plan_name: str) -> Plan:
        """Move an account to another plan (upgrade/downgrade).

        Existing usage is kept: a downgrade never deletes files or
        questions, it only blocks new actions above the new caps.
        """
        if plan_name not in self._plans:
            raise UnknownPlanError(f"unknown plan: {plan_name!r}")
        self._account(account_id).plan_name = plan_name
        return self._plans[plan_name]

    # -- files -----------------------------------------------------------
    def check_file(self, account_id: str, size_bytes: int) -> None:
        """Raise QuotaExceededError if a new file would break the plan."""
        if size_bytes <= 0:
            raise ValueError("size_bytes must be positive")
        plan = self.plan_for(account_id)
        usage = self._account(account_id)
        if (
            plan.max_file_bytes is not None
            and size_bytes > plan.max_file_bytes
        ):
            raise QuotaExceededError(
                "file_size", plan.max_file_bytes, size_bytes
            )
        if (
            plan.max_active_files is not None
            and len(usage.active_files) >= plan.max_active_files
        ):
            raise QuotaExceededError(
                "active_files",
                plan.max_active_files,
                len(usage.active_files),
            )

    def register_file(
        self, account_id: str, file_id: str, size_bytes: int
    ) -> None:
        if not file_id:
            raise ValueError("file_id must not be empty")
        usage = self._account(account_id)
        if file_id in usage.active_files:
            raise QuotaError(f"file already registered: {file_id!r}")
        self.check_file(account_id, size_bytes)
        usage.active_files[file_id] = size_bytes

    def unregister_file(self, account_id: str, file_id: str) -> bool:
        """Free a file slot; returns False if the file was unknown."""
        return self._account(account_id).active_files.pop(file_id, None) is not None

    # -- questions -------------------------------------------------------
    def _roll_period(self, usage: _AccountUsage, now: datetime) -> None:
        period = _period(now)
        if usage.questions_period != period:
            usage.questions_period = period
            usage.questions_used = 0

    def check_question(
        self, account_id: str, now: datetime | None = None
    ) -> None:
        now = now or datetime.now(timezone.utc)
        usage = self._account(account_id)
        self._roll_period(usage, now)
        plan = self.plan_for(account_id)
        if (
            plan.max_questions_per_month is not None
            and usage.questions_used >= plan.max_questions_per_month
        ):
            raise QuotaExceededError(
                "questions_per_month",
                plan.max_questions_per_month,
                usage.questions_used,
            )

    def record_question(
        self, account_id: str, now: datetime | None = None
    ) -> int:
        """Consume one question from the monthly quota; returns used."""
        now = now or datetime.now(timezone.utc)
        self.check_question(account_id, now)
        usage = self._account(account_id)
        usage.questions_used += 1
        return usage.questions_used

    # -- snapshot --------------------------------------------------------
    def usage_snapshot(
        self, account_id: str, now: datetime | None = None
    ) -> dict:
        """Current usage vs. caps, for the plan/limits screen."""
        now = now or datetime.now(timezone.utc)
        usage = self._account(account_id)
        self._roll_period(usage, now)
        plan = self.plan_for(account_id)
        return {
            "plan": plan.name,
            "active_files": len(usage.active_files),
            "max_active_files": plan.max_active_files,
            "max_file_bytes": plan.max_file_bytes,
            "questions_used": usage.questions_used,
            "max_questions_per_month": plan.max_questions_per_month,
            "questions_period": usage.questions_period,
            "retention_days": plan.retention_days,
        }
