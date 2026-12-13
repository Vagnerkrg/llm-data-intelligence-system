"""Per-machine licensing model (issue #209, Fase 4 on-premise).

Decision (approved product plan): monthly subscription with licenses
per machine for the on-premise install; the same account works for
personal and corporate use. Prices in reais are decided later, after
real-data testing -- this module invents no prices and no paid
service is required at this stage (provider-neutral).

This is the validated, stdlib-only model of activation, counting and
expiration: a license grants a number of machine seats for an account,
each activation binds one opaque machine fingerprint (hash only,
never raw hardware data), and an expired license stops new
activations while keeping the record auditable.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timezone

# License lifecycle states.
LICENSE_STATES = ("active", "expired", "revoked")


def fingerprint_machine(raw_identifier: str) -> str:
    """Hash a machine identifier; raw hardware data is never stored."""
    if not raw_identifier.strip():
        raise ValueError("machine identifier must not be empty")
    return hashlib.sha256(raw_identifier.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Activation:
    """One machine seat in use."""

    machine_fingerprint: str
    activated_at: datetime
    label: str = ""

    def __post_init__(self) -> None:
        if len(self.machine_fingerprint) != 64:
            raise ValueError("fingerprint must be a sha256 hex digest")


@dataclass
class MachineLicense:
    """Subscription license with a fixed number of machine seats."""

    account_id: str
    seats: int
    expires_at: datetime
    state: str = "active"
    activations: dict[str, Activation] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.account_id.strip():
            raise ValueError("account_id must not be empty")
        if self.seats < 1:
            raise ValueError("seats must be at least 1")
        if self.state not in LICENSE_STATES:
            raise ValueError(f"unknown license state: {self.state}")
        if self.expires_at.tzinfo is None:
            raise ValueError("expires_at must be timezone-aware")

    # -- counting -----------------------------------------------------
    @property
    def seats_used(self) -> int:
        return len(self.activations)

    @property
    def seats_available(self) -> int:
        return max(0, self.seats - self.seats_used)

    # -- expiration ---------------------------------------------------
    def is_expired(self, now: datetime | None = None) -> bool:
        moment = now or datetime.now(timezone.utc)
        return self.state == "expired" or moment >= self.expires_at

    def effective_state(self, now: datetime | None = None) -> str:
        if self.state == "revoked":
            return "revoked"
        return "expired" if self.is_expired(now) else "active"

    def days_remaining(self, now: datetime | None = None) -> int:
        moment = now or datetime.now(timezone.utc)
        return max(0, (self.expires_at - moment).days)

    # -- activation ---------------------------------------------------
    def can_activate(self, fingerprint: str, now: datetime | None = None) -> bool:
        if self.effective_state(now) != "active":
            return False
        if fingerprint in self.activations:  # re-activation is idempotent
            return True
        return self.seats_available > 0

    def activate(
        self,
        raw_machine_identifier: str,
        label: str = "",
        now: datetime | None = None,
    ) -> Activation:
        moment = now or datetime.now(timezone.utc)
        fingerprint = fingerprint_machine(raw_machine_identifier)
        existing = self.activations.get(fingerprint)
        if existing is not None and self.effective_state(moment) == "active":
            return existing
        if self.effective_state(moment) != "active":
            raise ValueError(f"license_not_active:{self.effective_state(moment)}")
        if self.seats_available <= 0:
            raise ValueError("no_seats_available")
        activation = Activation(
            machine_fingerprint=fingerprint,
            activated_at=moment,
            label=label,
        )
        self.activations[fingerprint] = activation
        return activation

    def deactivate(self, raw_machine_identifier: str) -> bool:
        """Free a seat; returns False when the machine was not active."""
        fingerprint = fingerprint_machine(raw_machine_identifier)
        return self.activations.pop(fingerprint, None) is not None

    def is_activated(self, raw_machine_identifier: str) -> bool:
        return fingerprint_machine(raw_machine_identifier) in self.activations

    # -- lifecycle ----------------------------------------------------
    def revoke(self) -> None:
        self.state = "revoked"

    def renew(self, new_expires_at: datetime) -> None:
        if new_expires_at.tzinfo is None:
            raise ValueError("new_expires_at must be timezone-aware")
        if new_expires_at <= self.expires_at:
            raise ValueError("renewal must extend expiration")
        self.expires_at = new_expires_at
        if self.state == "expired":
            self.state = "active"

    def summary(self, now: datetime | None = None) -> dict[str, object]:
        return {
            "account_id": self.account_id,
            "state": self.effective_state(now),
            "seats": self.seats,
            "seats_used": self.seats_used,
            "seats_available": self.seats_available,
            "expires_at": self.expires_at.isoformat(),
            "days_remaining": self.days_remaining(now),
        }
