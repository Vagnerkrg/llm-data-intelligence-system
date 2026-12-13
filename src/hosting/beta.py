"""Stable public beta hosting core (issue #239).

Provider-neutral, stdlib-only readiness model for putting the beta on a
stable public HTTPS URL at zero cost: either the owner's Moto G7 lab
server or a free tier. This module never creates an account, never
spends money and never holds secret values -- it records the target,
the required secret *names*, and the blockers that must clear before
the beta may be called publicly ready.

Gates (owner decisions, 2026-12-13): any paid plan / VPS and any new
hosting account require Vagner's explicit approval first. A free-tier
target without that approval is blocked, not silently allowed.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse

# Zero-cost targets only. "vps"/paid kinds are rejected outright here;
# they belong to the gated paid-infra path (issue #215), not the beta.
TARGET_KINDS = ("moto_g7", "free_tier")

# Secret names the beta needs configured on the host. Names only.
REQUIRED_SECRET_NAMES = ("LLM_API_KEY", "GROQ_API_KEY")

HEALTH_PATH = "/health"
PWA_PATH = "/"


@dataclass(frozen=True)
class BetaTarget:
    """Where the public beta would run, and what gates it."""

    kind: str
    public_url: str = ""
    source_branch: str = "main"
    owner_approved_account: bool = False
    configured_secret_names: tuple[str, ...] = ()
    debug_disabled: bool = False
    health_verified: bool = False
    pwa_verified: bool = False

    def __post_init__(self) -> None:
        if self.kind not in TARGET_KINDS:
            raise ValueError(
                f"kind must be one of {TARGET_KINDS} (paid/VPS is gated, "
                "see issue #215)"
            )
        if self.source_branch != "main":
            raise ValueError("beta deploys reproducibly from main only")
        if self.public_url:
            parsed = urlparse(self.public_url)
            if parsed.scheme != "https" or not parsed.hostname:
                raise ValueError("public_url must be an https URL with a host")
            if parsed.username or parsed.password:
                raise ValueError("public_url must not embed credentials")
            if parsed.query or parsed.fragment:
                raise ValueError("public_url must not carry query/fragment")

    def blockers(self) -> tuple[str, ...]:
        blockers: list[str] = []
        if not self.public_url:
            blockers.append("no_public_url_yet")
        if self.kind == "free_tier" and not self.owner_approved_account:
            blockers.append("account_not_approved_by_owner")
        blockers.extend(
            f"missing_secret:{name}"
            for name in REQUIRED_SECRET_NAMES
            if name not in self.configured_secret_names
        )
        if not self.debug_disabled:
            blockers.append("debug_enabled")
        if not self.health_verified:
            blockers.append("health_not_verified")
        if not self.pwa_verified:
            blockers.append("pwa_not_verified")
        return tuple(blockers)

    @property
    def ready(self) -> bool:
        return not self.blockers()

    def health_url(self) -> str:
        return self.public_url.rstrip("/") + HEALTH_PATH if self.public_url else ""

    def pwa_url(self) -> str:
        return self.public_url.rstrip("/") + PWA_PATH if self.public_url else ""

    def public_status(self) -> dict:
        """Safe-to-publish status: no secret values, no credentials."""
        return {
            "kind": self.kind,
            "public_url": self.public_url or None,
            "health_url": self.health_url() or None,
            "pwa_url": self.pwa_url() or None,
            "source_branch": self.source_branch,
            "required_secret_names": REQUIRED_SECRET_NAMES,
            "blockers": self.blockers(),
            "ready": self.ready,
        }


def redeploy_plan(target: BetaTarget) -> tuple[str, ...]:
    """Ordered, reproducible redeploy steps from main (no secret values)."""
    steps = [
        "fetch main and record the commit being deployed",
        "build/run the app from that commit on the beta target",
        "set required secrets by name on the host (values never in repo)",
        "confirm DEBUG=false in production configuration",
    ]
    if target.public_url:
        steps.append(f"verify GET {target.health_url()} responds ok")
        steps.append(f"verify PWA loads at {target.pwa_url()}")
    else:
        steps.append("verify GET /health and the PWA on the public URL")
    steps.append("on failure, roll back to the previous recorded commit")
    return tuple(steps)
