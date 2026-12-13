"""Tests for store publication readiness (issue #206)."""

import pytest

from src.pwa.store_readiness import (
    PAID_OR_ACCOUNT_STEPS,
    PublicationGate,
    StoreListing,
    store_checklist,
)


def _ready_listing() -> StoreListing:
    return StoreListing(
        app_name="LLM Data Intelligence",
        short_description="Pergunte aos seus dados",
        full_description="Perguntas em linguagem natural sobre planilhas e documentos.",
        privacy_policy_url="https://vagner.is-a.dev/privacidade",
        support_url="https://vagner.is-a.dev/",
        icon_ready=True,
        screenshots_ready=True,
        age_rating_ready=True,
        data_safety_ready=True,
    )


def test_empty_listing_misses_everything():
    listing = StoreListing("", "", "", "", "")
    assert not listing.listing_ready
    assert "app_name" in listing.missing()
    assert "privacy_policy_url" in listing.missing()


def test_privacy_url_must_be_https():
    listing = _ready_listing()
    insecure = StoreListing(
        listing.app_name, listing.short_description, listing.full_description,
        "http://example.com/privacidade", listing.support_url,
        True, True, True, True,
    )
    assert "privacy_policy_url" in insecure.missing()


def test_ready_listing_has_no_missing():
    assert _ready_listing().listing_ready
    assert _ready_listing().missing() == ()


def test_publication_blocked_by_default():
    gate = PublicationGate()
    assert not gate.publication_allowed(_ready_listing())
    assert "pwa_not_validated" in gate.blockers(_ready_listing())
    assert "paid_accounts_not_approved" in gate.blockers(_ready_listing())


def test_publication_blocked_without_owner_approval():
    gate = PublicationGate(pwa_validated=True)
    assert not gate.publication_allowed(_ready_listing())


def test_publication_blocked_without_pwa_validation():
    gate = PublicationGate(owner_approved_paid_accounts=True)
    assert not gate.publication_allowed(_ready_listing())


def test_publication_allowed_only_when_all_gates_pass():
    gate = PublicationGate(pwa_validated=True, owner_approved_paid_accounts=True)
    assert gate.publication_allowed(_ready_listing())


def test_incomplete_listing_blocks_even_with_approval():
    gate = PublicationGate(pwa_validated=True, owner_approved_paid_accounts=True)
    assert not gate.publication_allowed(StoreListing("", "", "", "", ""))


def test_checklist_separates_gated_steps():
    result = store_checklist("google_play", _ready_listing(), PublicationGate())
    assert result["gated_steps"] == PAID_OR_ACCOUNT_STEPS
    assert result["preparable_missing"] == ()
    assert result["publication_allowed"] is False


def test_unknown_store_rejected():
    with pytest.raises(ValueError):
        store_checklist("some_store", _ready_listing(), PublicationGate())
