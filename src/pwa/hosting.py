"""SaaS hosting plan model for launch (issue #207).

Decision (approved product plan + audit note 2026-12-13): free hosting
now (lab server + free tiers), VPS only when there is revenue and with
Vagner's explicit approval. Beta AI provider is Groq free tier, with the
key held only as a secret -- this module records secret *names* and
whether each is configured, never values. The production gate already
closed green with the configured secrets; this model keeps that state
checkable without exposing anything sensitive. No paid service is
required at this stage and no price is invented here.
"""

from __future__ import annotations

from dataclasses import dataclass

# Hosting stages, in order. Only the first two are free.
HOSTING_STAGES = ("lab_server", "free_tier", "vps")
FREE_STAGES = ("lab_server", "free_tier")

# Secret names the production gate requires. Names only, never values.
REQUIRED_SECRET_NAMES = ("LLM_API_KEY", "GROQ_API_KEY")

# Beta AI provider decision: Groq free tier (approved 2026-12-12).
BETA_AI_PROVIDER = "groq_free"


@dataclass(frozen=True)
class HostingPlan:
    """Where the SaaS runs now, and what gates the next stage."""

    stage: str = "lab_server"
    revenue_started: bool = False
    owner_approved_vps: bool = False

    def __post_init__(self) -> None:
        if self.stage not in HOSTING_STAGES:
            raise ValueError(f"unknown hosting stage: {self.stage}")

    @property
    def is_free(self) -> bool:
        return self.stage in FREE_STAGES

    def vps_blockers(self) -> tuple[str, ...]:
        blockers = []
        if not self.revenue_started:
            blockers.append("no_revenue_yet")
        if not self.owner_approved_vps:
            blockers.append("vps_not_approved")
        return tuple(blockers)

    @property
    def vps_allowed(self) -> bool:
        return not self.vps_blockers()


@dataclass(frozen=True)
class ProductionGate:
    """Launch readiness of the production environment (names only)."""

    configured_secret_names: tuple[str, ...] = ()
    debug_disabled: bool = False
    ai_provider: str = BETA_AI_PROVIDER

    def missing_secrets(self) -> tuple[str, ...]:
        return tuple(
            name
            for name in REQUIRED_SECRET_NAMES
            if name not in self.configured_secret_names
        )

    def blockers(self) -> tuple[str, ...]:
        blockers = [f"missing_secret:{name}" for name in self.missing_secrets()]
        if not self.debug_disabled:
            blockers.append("debug_enabled")
        if self.ai_provider != BETA_AI_PROVIDER:
            blockers.append("beta_provider_not_groq_free")
        return tuple(blockers)

    @property
    def launch_ready(self) -> bool:
        return not self.blockers()


def hosting_checklist(plan: HostingPlan, gate: ProductionGate) -> dict:
    """Launch checklist separating free-now from gated paid steps."""
    return {
        "stage": plan.stage,
        "is_free": plan.is_free,
        "ai_provider": gate.ai_provider,
        "required_secret_names": REQUIRED_SECRET_NAMES,
        "missing_secrets": gate.missing_secrets(),
        "production_blockers": gate.blockers(),
        "launch_ready": gate.launch_ready,
        "vps_blockers": plan.vps_blockers(),
        "vps_allowed": plan.vps_allowed,
    }
