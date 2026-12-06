"""Tests for observability audit events (issue #159)."""

import pytest

from src.observability.services.audit import (
    EVENT_ALERTS_ACCESS,
    EVENT_SLOS_ACCESS,
    log_observability_event,
)


def test_event_returns_the_logged_context():
    context = log_observability_event(
        event=EVENT_SLOS_ACCESS,
        outcome="allowed",
        actor="full",
        resource="slos",
        details={"samples": 12},
    )
    assert context["event"] == EVENT_SLOS_ACCESS
    assert context["outcome"] == "allowed"
    assert context["actor"] == "full"
    assert context["resource"] == "slos"
    assert context["details"] == {"samples": 12}


def test_event_without_actor_or_resource_omits_them():
    context = log_observability_event(
        event=EVENT_ALERTS_ACCESS,
        outcome="denied",
    )
    assert context == {
        "event": EVENT_ALERTS_ACCESS,
        "outcome": "denied",
    }


def test_unknown_event_raises():
    with pytest.raises(ValueError):
        log_observability_event(event="nope", outcome="allowed")


def test_unknown_outcome_raises():
    with pytest.raises(ValueError):
        log_observability_event(
            event=EVENT_SLOS_ACCESS,
            outcome="maybe",
        )


def test_secret_details_are_redacted():
    context = log_observability_event(
        event=EVENT_SLOS_ACCESS,
        outcome="allowed",
        actor="full",
        resource="slos",
        details={"api_key": "secret-key", "samples": 3},
    )
    assert context["details"]["api_key"] == "***"
    assert context["details"]["samples"] == 3
