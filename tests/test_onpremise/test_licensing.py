"""Tests for per-machine licensing (issue #209)."""

from datetime import datetime, timedelta, timezone

import pytest

from src.onpremise.licensing import (
    MachineLicense,
    fingerprint_machine,
)

NOW = datetime(2026, 12, 13, tzinfo=timezone.utc)


def _license(seats=2, days=30) -> MachineLicense:
    return MachineLicense(
        account_id="acct-1",
        seats=seats,
        expires_at=NOW + timedelta(days=days),
    )


def test_fingerprint_is_hash_not_raw():
    fp = fingerprint_machine("machine-serial-123")
    assert len(fp) == 64
    assert "machine-serial-123" not in fp


def test_empty_machine_identifier_rejected():
    with pytest.raises(ValueError):
        fingerprint_machine("   ")


def test_activation_counts_seats():
    lic = _license(seats=2)
    lic.activate("pc-casa", now=NOW)
    lic.activate("pc-empresa", now=NOW)
    assert lic.seats_used == 2
    assert lic.seats_available == 0


def test_no_seats_available_blocks_new_machine():
    lic = _license(seats=1)
    lic.activate("pc-1", now=NOW)
    with pytest.raises(ValueError, match="no_seats_available"):
        lic.activate("pc-2", now=NOW)


def test_reactivation_same_machine_is_idempotent():
    lic = _license(seats=1)
    first = lic.activate("pc-1", now=NOW)
    again = lic.activate("pc-1", now=NOW + timedelta(days=1))
    assert first == again
    assert lic.seats_used == 1


def test_deactivate_frees_seat():
    lic = _license(seats=1)
    lic.activate("pc-1", now=NOW)
    assert lic.deactivate("pc-1") is True
    assert lic.deactivate("pc-1") is False
    lic.activate("pc-2", now=NOW)
    assert lic.is_activated("pc-2")


def test_expired_license_blocks_activation():
    lic = _license(days=10)
    later = NOW + timedelta(days=11)
    assert lic.effective_state(later) == "expired"
    with pytest.raises(ValueError, match="license_not_active:expired"):
        lic.activate("pc-1", now=later)


def test_revoked_license_blocks_activation():
    lic = _license()
    lic.revoke()
    with pytest.raises(ValueError, match="license_not_active:revoked"):
        lic.activate("pc-1", now=NOW)


def test_renewal_extends_and_reactivates_expired():
    lic = _license(days=10)
    lic.state = "expired"
    lic.renew(NOW + timedelta(days=40))
    assert lic.effective_state(NOW) == "active"
    assert lic.days_remaining(NOW) == 40


def test_renewal_must_extend():
    lic = _license(days=30)
    with pytest.raises(ValueError):
        lic.renew(NOW + timedelta(days=10))


def test_invalid_license_rejected():
    with pytest.raises(ValueError):
        _license(seats=0)
    with pytest.raises(ValueError):
        MachineLicense(account_id="", seats=1, expires_at=NOW)
    with pytest.raises(ValueError):
        MachineLicense(
            account_id="a", seats=1, expires_at=datetime(2027, 1, 1)
        )


def test_summary_reports_counting_and_expiration():
    lic = _license(seats=3, days=30)
    lic.activate("pc-1", now=NOW)
    summary = lic.summary(NOW)
    assert summary["state"] == "active"
    assert summary["seats_used"] == 1
    assert summary["seats_available"] == 2
    assert summary["days_remaining"] == 30
