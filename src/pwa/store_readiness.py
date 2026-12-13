"""Store publication readiness model for the PWA (issue #206).

Decision (approved product plan + audit note 2026-12-13): PWA first,
stores later. Apple/Google developer accounts cost money and are only
created after the PWA is validated AND with Vagner's explicit approval.
This module is the zero-cost preparatory part: a validated checklist of
what each store requires, the listing metadata that can be prepared
now, and a readiness gate that refuses to mark publication as allowed
until the PWA is validated and approval is recorded. No account is
created, no fee is assumed, and no store price is invented here.
"""

from __future__ import annotations

from dataclasses import dataclass

STORES = ("apple_app_store", "google_play")

# Requirements that can be prepared without any paid account.
PREPARABLE_ITEMS = (
    "app_name",
    "short_description",
    "full_description",
    "privacy_policy_url",
    "support_url",
    "icon",
    "screenshots",
    "age_rating_answers",
    "data_safety_answers",
)

# Steps that cost money or need an account: gated, never done silently.
PAID_OR_ACCOUNT_STEPS = (
    "developer_account",
    "store_review_submission",
)


@dataclass(frozen=True)
class StoreListing:
    """Listing metadata prepared ahead of any store account."""

    app_name: str
    short_description: str
    full_description: str
    privacy_policy_url: str
    support_url: str
    icon_ready: bool = False
    screenshots_ready: bool = False
    age_rating_ready: bool = False
    data_safety_ready: bool = False

    def missing(self) -> tuple[str, ...]:
        missing = []
        if not self.app_name.strip():
            missing.append("app_name")
        if not self.short_description.strip():
            missing.append("short_description")
        if not self.full_description.strip():
            missing.append("full_description")
        if not self.privacy_policy_url.startswith("https://"):
            missing.append("privacy_policy_url")
        if not self.support_url.startswith("https://"):
            missing.append("support_url")
        if not self.icon_ready:
            missing.append("icon")
        if not self.screenshots_ready:
            missing.append("screenshots")
        if not self.age_rating_ready:
            missing.append("age_rating_answers")
        if not self.data_safety_ready:
            missing.append("data_safety_answers")
        return tuple(missing)

    @property
    def listing_ready(self) -> bool:
        return not self.missing()


@dataclass(frozen=True)
class PublicationGate:
    """Whether store publication may proceed. Default: not allowed."""

    pwa_validated: bool = False
    owner_approved_paid_accounts: bool = False

    def blockers(self, listing: StoreListing) -> tuple[str, ...]:
        blockers = list(listing.missing())
        if not self.pwa_validated:
            blockers.append("pwa_not_validated")
        if not self.owner_approved_paid_accounts:
            blockers.append("paid_accounts_not_approved")
        return tuple(blockers)

    def publication_allowed(self, listing: StoreListing) -> bool:
        return not self.blockers(listing)


def store_checklist(store: str, listing: StoreListing, gate: PublicationGate) -> dict:
    """Checklist for one store, separating free prep from gated steps."""
    if store not in STORES:
        raise ValueError(f"unknown store: {store}")
    return {
        "store": store,
        "preparable_done": tuple(
            item for item in PREPARABLE_ITEMS if item not in listing.missing()
        ),
        "preparable_missing": listing.missing(),
        "gated_steps": PAID_OR_ACCOUNT_STEPS,
        "blockers": gate.blockers(listing),
        "publication_allowed": gate.publication_allowed(listing),
    }
