"""Tests for issue #92 (stdlib unittest; no real credential anywhere)."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.authentication.models import (AuthenticationContext,
                                       CredentialPresentation, Identity)
from src.authentication.platform import (REQUIRED_CAPABILITIES,
                                         AuthenticationBaselinePlatform)
from src.authentication.service import (AuthenticationFailure,
                                        AuthenticationService)

NOW = datetime(2026, 12, 6, 5, 0, tzinfo=timezone.utc)


def verifier(presentation):
    if presentation.credential_reference == "ref:known-principal":
        return Identity(principal_id="svc-1", principal_type="service")
    if presentation.credential_reference == "ref:expired":
        return Identity(principal_id="svc-2",
                        expires_at=NOW - timedelta(hours=1))
    if presentation.credential_reference == "ref:disabled":
        return Identity(principal_id="svc-3", enabled=False)
    return None


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.service = AuthenticationService(verifier, clock=lambda: NOW)

    def test_success_creates_context(self):
        context = self.service.authenticate(
            CredentialPresentation("api_key", "ref:known-principal"))
        self.assertTrue(context.authenticated)
        self.assertEqual(context.principal_id, "svc-1")
        self.assertEqual(context.auth_method, "api_key")
        self.assertGreater(context.expires_at, NOW)

    def test_missing_invalid_expired_disabled_are_generic_401(self):
        cases = [None, CredentialPresentation("api_key", ""),
                 CredentialPresentation("api_key", "ref:unknown"),
                 CredentialPresentation("api_key", "ref:expired"),
                 CredentialPresentation("api_key", "ref:disabled")]
        for presentation in cases:
            with self.assertRaises(AuthenticationFailure) as caught:
                self.service.authenticate(presentation)
            self.assertEqual(caught.exception.status_code, 401)
            self.assertEqual(str(caught.exception), "unauthorized")

    def test_events_recorded_without_credential(self):
        self.service.authenticate(
            CredentialPresentation("api_key", "ref:known-principal"))
        with self.assertRaises(AuthenticationFailure):
            self.service.authenticate(
                CredentialPresentation("api_key", "ref:unknown"))
        events = self.service.events()
        self.assertEqual([e["event"] for e in events],
                         ["authentication_success", "authentication_failure"])
        self.assertNotIn("ref:", str(events))

    def test_context_propagation_and_expiry(self):
        context = self.service.authenticate(
            CredentialPresentation("api_key", "ref:known-principal"))
        with self.service.propagate(context):
            self.assertEqual(
                AuthenticationService.current_context().principal_id, "svc-1")
        self.assertIsNone(AuthenticationService.current_context())
        stale = AuthenticationContext(
            principal_id="svc-1", authenticated=True, auth_method="api_key",
            issued_at=NOW - timedelta(days=1),
            expires_at=NOW - timedelta(hours=1))
        with self.assertRaises(AuthenticationFailure):
            self.service.validate_context(stale)

    def test_unknown_method_rejected(self):
        with self.assertRaises(ValueError):
            CredentialPresentation("carrier_pigeon", "ref:x")


class PlatformTests(unittest.TestCase):
    def setUp(self):
        self.platform = AuthenticationBaselinePlatform(clock=lambda: NOW)

    def _declare_complete(self):
        self.platform.declare_method({
            "method": "api_key", "declared_by": "alice",
            "config_reference": "env:LLM_API_KEY",
            "expiry_policy_hours": 720, "approved_by": "bob"})
        self.platform.declare_endpoint({
            "path": "/api/v1/ask", "protected": True, "declared_by": "alice",
            "methods": ["api_key"]})
        self.platform.declare_endpoint({
            "path": "/health", "protected": False, "declared_by": "alice",
            "public_justification": "liveness probe, no data"})
        for capability in REQUIRED_CAPABILITIES:
            self.platform.declare_capability(
                {"capability": capability, "declared_by": "alice"})

    def test_empty_is_insufficient_data(self):
        result = self.platform.evaluate()
        self.assertEqual(result["status"], "insufficient data")
        self.assertFalse(result["ready"])

    def test_complete_baseline_ready(self):
        self._declare_complete()
        self.assertTrue(self.platform.evaluate()["ready"])

    def test_self_approval_and_missing_expiry_block(self):
        self.platform.declare_method({
            "method": "api_key", "declared_by": "alice",
            "config_reference": "env:LLM_API_KEY", "approved_by": "alice"})
        blockers = " ".join(self.platform.evaluate()["blockers"])
        self.assertIn("second person", blockers)
        self.assertIn("expiry policy", blockers)

    def test_public_without_justification_blocks(self):
        self._declare_complete()
        self.platform.declare_endpoint({
            "path": "/api/v1/admin", "protected": False,
            "declared_by": "alice"})
        self.assertFalse(self.platform.evaluate()["ready"])

    def test_secret_like_payload_rejected(self):
        with self.assertRaises(ValueError):
            self.platform.declare_method({
                "method": "api_key", "declared_by": "alice",
                "api_key": "should-never-be-here"})


if __name__ == "__main__":
    unittest.main()
