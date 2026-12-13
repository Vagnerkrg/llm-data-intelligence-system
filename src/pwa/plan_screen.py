"""Plan, limits and upgrade screen model for the PWA (issue #205).

Stdlib-only, provider-neutral model of the plan screen: current plan,
usage versus each cap from issue #197 (active files, file size,
questions per month, retention), warning thresholds, and upgrade /
downgrade options from the plan catalog. Prices are NOT shown here:
values in reais are only fixed after real-usage validation, per the
approved product plan, so the screen carries limits, never invented
prices. Billing itself is a later phase; this model only decides what
the screen shows and which change may be requested. Corporate members
are read-only (issue #199): only the account owner may request a
plan change.
"""

from __future__ import annotations

from dataclasses import dataclass

WARNING_RATIO = 0.8
PLAN_ORDER = ("basic", "personal", "professional")


@dataclass(frozen=True)
class LimitUsage:
    """One cap on the plan screen: used vs limit (None = unlimited)."""

    dimension: str
    used: int
    limit: int | None

    @property
    def unlimited(self) -> bool:
        return self.limit is None

    @property
    def ratio(self) -> float:
        if self.limit is None:
            return 0.0
        return min(self.used / self.limit, 1.0) if self.limit else 1.0

    @property
    def state(self) -> str:
        if self.limit is None:
            return "ok"
        if self.used >= self.limit:
            return "exceeded"
        if self.ratio >= WARNING_RATIO:
            return "warning"
        return "ok"

    def label(self) -> str:
        if self.limit is None:
            return f"{self.used} / ilimitado"
        return f"{self.used} / {self.limit}"


@dataclass(frozen=True)
class PlanScreen:
    """Everything the plan screen renders for one account."""

    current_plan: str
    limits: tuple
    is_owner: bool = True

    @property
    def needs_attention(self) -> bool:
        return any(item.state != "ok" for item in self.limits)

    @property
    def can_request_change(self) -> bool:
        # Corporate members are read-only (issue #199).
        return self.is_owner


def build_plan_screen(plan, *, active_files: int, questions_used: int,
                      largest_file_bytes: int = 0, is_owner: bool = True):
    """Build the screen from a src.accounts.plans.Plan (duck-typed)."""
    return PlanScreen(
        current_plan=plan.name,
        limits=(
            LimitUsage("active_files", active_files, plan.max_active_files),
            LimitUsage("file_size_bytes", largest_file_bytes,
                       plan.max_file_bytes),
            LimitUsage("questions_per_month", questions_used,
                       plan.max_questions_per_month),
        ),
        is_owner=is_owner,
    )


def upgrade_options(current_plan: str, catalog) -> list:
    """Plans above the current one, in catalog order (no prices)."""
    if current_plan not in PLAN_ORDER:
        return []
    index = PLAN_ORDER.index(current_plan)
    return [catalog[name] for name in PLAN_ORDER[index + 1:]
            if name in catalog]


def validate_plan_change(current_plan: str, target_plan: str, catalog,
                         *, is_owner: bool = True) -> list:
    """Errors blocking a plan-change request; empty = may request.

    Downgrade is allowed and never deletes usage (issue #197); it only
    blocks new actions above the new caps, which the screen must say.
    """
    errors = []
    if not is_owner:
        errors.append("Somente o dono da conta pode mudar o plano.")
    if target_plan not in catalog:
        errors.append("Plano desconhecido.")
    elif target_plan == current_plan:
        errors.append("Este ja e o plano atual.")
    return errors


def change_notice(current_plan: str, target_plan: str) -> str:
    """Honest notice shown before confirming a change (no prices)."""
    if current_plan in PLAN_ORDER and target_plan in PLAN_ORDER:
        if PLAN_ORDER.index(target_plan) < PLAN_ORDER.index(current_plan):
            return ("Ao reduzir o plano, nada e apagado: arquivos e "
                    "historico ficam, mas novas acoes acima dos novos "
                    "limites ficam bloqueadas.")
    return "Os novos limites passam a valer na confirmacao."
