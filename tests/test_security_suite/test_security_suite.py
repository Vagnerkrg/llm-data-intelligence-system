"""Security test suite (issue #99): cross-boundary scenarios over the
#92-#98 modules. Stdlib unittest, fake values only, no real credential.
Unit tests live with each module; these prove the boundaries compose:
401 without credentials, 403 + audit on deny, sanitized rejection of
malicious input, secrets redacted everywhere, governance decisions and
bypass denial, and one authenticated pipeline with a correlation id."""
import json
import logging
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.audit_trail.config import AuditTrailConfig  # noqa: E402
from src.audit_trail.platform import AuditTrailService  # noqa: E402
from src.authentication.models import (  # noqa: E402
    CredentialPresentation, Identity)
from src.authentication.service import (  # noqa: E402
    AuthenticationFailure, AuthenticationService)
from src.authorization.models import (  # noqa: E402
    AuthorizationContext, Permission, Policy, Resource, Role,
    permission_catalog)
from src.authorization.service import (  # noqa: E402
    AccessDenied, AuthorizationService)
from src.config_security.core import (  # noqa: E402
    ChainProvider, ConfigError, ConfigField, EnvironmentProvider,
    MappingProvider, SecretValue, TypedConfigLoader, redact_text,
    safe_exception_message, scan_for_leakage)
from src.data_protection.core import (  # noqa: E402
    SecureLoggingFormatter, format_trace, redact_payload,
    sanitize_error, sanitize_response)
from src.governance.core import (  # noqa: E402
    CognitivePolicy, EvolutionPolicy, GovernanceContext, GovernancePolicy,
    GovernanceRule, GovernanceService, ToolPolicy)
from src.input_security.config import InputSecurityConfig  # noqa: E402
from src.input_security.validator import (  # noqa: E402
    InputSecurityError, validate_value)
from src.security_suite.catalog import ALL_SCENARIOS  # noqa: E402
from src.security_suite.config import SecuritySuiteConfig  # noqa: E402
from src.security_suite.platform import SecuritySuitePlatform  # noqa: E402
from src.security_suite.store import JsonlStore  # noqa: E402

NOW = datetime(2026, 12, 6, 5, 0, tzinfo=timezone.utc)
FAKE = "fake-test-value-0123456789"


def verifier(presentation):
    if presentation.credential_reference == "ref:alice":
        return Identity(principal_id="alice", principal_type="human")
    return None


def authz_policy(effect="allow", **kw):
    base = dict(policy_id="p1", effect=effect,
                permissions=frozenset({Permission("memory", "read")}),
                principal_ids=frozenset({"alice"}), declared_by="bob",
                approved_by="carol", declared_at=NOW.isoformat())
    base.update(kw)
    return Policy(**base)


def governance_policy():
    return GovernancePolicy(
        policy_id="gov-1", version="1", declared_by="a", approved_by="b",
        declared_at=NOW.isoformat(),
        rules=(GovernanceRule("r1", "allow", "search", ("execute",),
                              roles=("operator",)),),
        tool_policies=(ToolPolicy("search", risk_level="low",
                                  allowed_parameters=("query",)),),
        cognitive_policies=tuple(
            CognitivePolicy(c, risk_level="medium",
                            allowed_actions=("read",),
                            forbidden_actions=("wipe",),
                            require_approval_actions=("modify",))
            for c in ("learning", "knowledge", "memory", "cognitive")),
        evolution_policy=EvolutionPolicy(
            risk_level="high", allowed_actions=("adapt",),
            forbidden_actions=("self_rewrite",)),
        forbidden_operations=("search:delete",))


GOV_CTX = GovernanceContext(principal_id="alice", authenticated=True,
                            execution_id="exec-1", correlation_id="corr-1",
                            roles=("operator",))


class AuthenticationBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.service = AuthenticationService(verifier, clock=lambda: NOW)

    def test_no_and_invalid_credentials_are_generic_401(self):
        for presentation in (None,
                             CredentialPresentation("api_key", ""),
                             CredentialPresentation("api_key", "ref:nope")):
            with self.assertRaises(AuthenticationFailure) as caught:
                self.service.authenticate(presentation)
            self.assertEqual(caught.exception.status_code, 401)
            self.assertEqual(str(caught.exception), "unauthorized")
        self.assertNotIn("ref:", str(self.service.events()))

    def test_valid_credential_authenticates_and_propagates(self):
        context = self.service.authenticate(
            CredentialPresentation("api_key", "ref:alice"))
        self.assertTrue(context.authenticated)
        with self.service.propagate(context):
            self.assertEqual(
                AuthenticationService.current_context().principal_id,
                "alice")
        self.assertIsNone(AuthenticationService.current_context())

    def test_verifier_is_substitutable_dependency_injection(self):
        other = AuthenticationService(
            lambda p: Identity(principal_id="svc-9"), clock=lambda: NOW)
        context = other.authenticate(
            CredentialPresentation("mtls", "ref:anything"))
        self.assertEqual(context.principal_id, "svc-9")


class AuthorizationBoundaryTests(unittest.TestCase):
    CTX = AuthorizationContext("alice", authenticated=True,
                               roles=frozenset({"reader"}))

    def test_deny_by_default_and_least_privilege(self):
        svc = AuthorizationService()
        decision = svc.evaluate(self.CTX, Resource("m1", "memory"), "read")
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, "deny_by_default")
        with self.assertRaises(ValueError):
            Role("superuser", frozenset(permission_catalog()))

    def test_authenticated_deny_is_generic_403_with_event(self):
        svc = AuthorizationService(policies=[
            authz_policy(), authz_policy(effect="deny", policy_id="p2")])
        with self.assertRaises(AccessDenied) as caught:
            svc.require(self.CTX, Resource("m1", "memory"), "read")
        self.assertEqual(caught.exception.status_code, 403)
        self.assertEqual(str(caught.exception), "access denied")
        self.assertTrue(svc.failures())

    def test_unauthenticated_context_never_authorized(self):
        svc = AuthorizationService(policies=[authz_policy()])
        anon = AuthorizationContext("alice", authenticated=False)
        self.assertFalse(
            svc.evaluate(anon, Resource("m1", "memory"), "read").allowed)


class InputSecurityBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.config = InputSecurityConfig(
            max_depth=3, max_string_length=10, max_collection_items=3)

    def test_oversized_and_amplified_input_rejected(self):
        with self.assertRaises(InputSecurityError):
            validate_value("x" * 11, self.config)
        with self.assertRaises(InputSecurityError):
            validate_value([1, 2, 3, 4], self.config)

    def test_invalid_types_values_nested_and_unicode_rejected(self):
        with self.assertRaises(InputSecurityError):
            validate_value({"age": float("inf")}, self.config)
        with self.assertRaises(InputSecurityError):
            validate_value({1: "non-string key"}, self.config)
        deep = current = {}
        for _ in range(6):
            current["a"] = {}
            current = current["a"]
        with self.assertRaises(InputSecurityError):
            validate_value(deep, self.config)
        with self.assertRaises(InputSecurityError):
            validate_value("bad\u202eevil", self.config)
        with self.assertRaises(InputSecurityError):
            validate_value("bad\x00null", self.config)
        validate_value({"name": "Ana", "age": 30}, self.config)

    def test_rejection_error_is_sanitized(self):
        with self.assertRaises(InputSecurityError) as caught:
            validate_value({"name": FAKE + "x" * 20}, self.config)
        self.assertNotIn(FAKE, str(caught.exception))
        self.assertTrue(caught.exception.code)


SPECS = [
    ConfigField("environment", "ENVIRONMENT", "public", "str", True,
                allowed_values=("development", "staging", "production")),
    ConfigField("api_key", "LLM_API_KEY", "secret", required=True),
]


class SecretsBoundaryTests(unittest.TestCase):
    def test_missing_placeholder_and_short_secrets_fail_fast(self):
        for values in ({"ENVIRONMENT": "staging"},
                       {"ENVIRONMENT": "staging", "LLM_API_KEY": "changeme"},
                       {"ENVIRONMENT": "staging", "LLM_API_KEY": "short"}):
            with self.assertRaises(ConfigError):
                TypedConfigLoader(MappingProvider(values)).load(SPECS)

    def test_secret_never_rendered_or_leaked(self):
        loaded = TypedConfigLoader(MappingProvider(
            {"ENVIRONMENT": "staging", "LLM_API_KEY": FAKE})).load(SPECS)
        self.assertEqual(loaded.public_view()["api_key"], "***")
        self.assertNotIn(FAKE, repr(loaded.public_view()))
        secret = SecretValue(FAKE)
        for rendered in (repr(secret), str(secret), f"{secret}"):
            self.assertNotIn(FAKE, rendered)
        self.assertNotIn(FAKE, redact_text(f"Bearer {FAKE}"))
        self.assertNotIn(FAKE, safe_exception_message(
            RuntimeError(f"failed with {FAKE}"), [FAKE]))

    def test_hardcoded_secret_scan_carries_no_value(self):
        findings = scan_for_leakage(f'api_key = "{FAKE}"\nplain\n')
        self.assertTrue(findings)
        self.assertNotIn(FAKE, repr(findings))
        self.assertEqual(scan_for_leakage("ENVIRONMENT=staging\n"), [])

    def test_provider_chain_dependency_injection(self):
        chain = ChainProvider([MappingProvider({}),
                               EnvironmentProvider(
                                   {"ENVIRONMENT": "staging",
                                    "LLM_API_KEY": FAKE})])
        loaded = TypedConfigLoader(chain).load(SPECS)
        self.assertEqual(loaded.values["environment"], "staging")


class DataProtectionBoundaryTests(unittest.TestCase):
    def test_secret_redacted_in_log_trace_error_and_response(self):
        record = logging.LogRecord(
            "test", logging.INFO, __file__, 1,
            "exec-1 call api_key=%s", (FAKE,), None)
        record.fields = {"token": FAKE, "execution_id": "exec-1"}
        line = SecureLoggingFormatter().format(record)
        self.assertNotIn(FAKE, line)
        self.assertIn("exec-1", line)
        trace = format_trace({"execution_id": "exec-1", "api_key": FAKE,
                              "prompt": "hello"})
        self.assertNotIn(FAKE, json.dumps(trace))
        self.assertNotIn("hello", json.dumps(trace))
        error = sanitize_error(RuntimeError(f"boom api_key={FAKE}"))
        self.assertNotIn(FAKE, json.dumps(error))
        response = sanitize_response(
            {"api_key": FAKE, "email": "someone@example.com", "ok": 1})
        self.assertNotIn(FAKE, json.dumps(response))
        self.assertNotIn("someone", json.dumps(response))
        self.assertEqual(response["ok"], 1)

    def test_sanitize_does_not_mutate_input(self):
        original = {"api_key": FAKE}
        redact_payload(original)
        self.assertEqual(original["api_key"], FAKE)


class AuditBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "audit.jsonl")
        self.service = AuditTrailService(
            AuditTrailConfig(store_path=self.path))

    def tearDown(self):
        self.tmp.cleanup()

    def test_deny_event_correlated_and_secret_free(self):
        self.service.record(
            "authorization_denied", "read", "memory", "denied",
            resource_id="m1", principal_id="alice", execution_id="exec-1",
            correlation_id="corr-1",
            metadata={"api_key": FAKE, "note": "ok"})
        events = self.service.query(execution_id="exec-1")
        self.assertEqual(len(events), 1)
        self.assertIn("corr-1", json.dumps(events))
        raw = Path(self.path).read_text(encoding="utf-8")
        self.assertNotIn(FAKE, raw)
        self.assertTrue(self.service.verify_chain()["valid"])

    def test_tamper_detected_and_failure_never_breaks_operation(self):
        self.service.record("authorization_denied", "read", "memory",
                            "denied", principal_id="alice",
                            execution_id="exec-1", correlation_id="corr-1")
        lines = Path(self.path).read_text(encoding="utf-8").splitlines()
        record = json.loads(lines[0])
        record["outcome"] = "allowed"
        Path(self.path).write_text(json.dumps(record) + "\n",
                                   encoding="utf-8")
        self.assertFalse(self.service.verify_chain()["valid"])
        # Invalid event is counted as failure, not raised by default.
        self.assertIsNone(self.service.record(
            "not_a_type", "read", "memory", "denied"))


class GovernanceBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.service = GovernanceService(policy=governance_policy())

    def test_allow_deny_and_require_approval(self):
        allow = self.service.evaluate(
            GOV_CTX, kind="tool", resource="search", action="execute",
            parameters=("query",), now=NOW)
        self.assertEqual(allow.decision, "allow")
        self.assertTrue(allow.receipt)
        deny = self.service.evaluate(
            GOV_CTX, kind="tool", resource="search", action="export",
            now=NOW)
        self.assertEqual(deny.decision, "deny")
        approval = self.service.evaluate(
            GOV_CTX, kind="memory", resource="memory", action="modify",
            now=NOW)
        self.assertEqual(approval.decision, "require_approval")

    def test_forbidden_and_bypass_attempts_denied(self):
        forbidden = self.service.evaluate(
            GOV_CTX, kind="tool", resource="search", action="delete",
            now=NOW)
        self.assertEqual((forbidden.decision, forbidden.risk_level),
                         ("deny", "critical"))
        with self.assertRaises(ValueError):
            self.service.override(GOV_CTX, forbidden, approver="bob",
                                  reason="please", now=NOW)
        unknown = self.service.evaluate(
            GOV_CTX, kind="tool", resource="shell", action="execute",
            now=NOW)
        self.assertEqual(unknown.decision, "deny")
        anon = GovernanceContext(principal_id="", authenticated=False)
        self.assertEqual(self.service.evaluate(
            anon, kind="tool", resource="search", action="execute",
            parameters=("query",), now=NOW).decision, "deny")
        self.assertFalse(self.service.consume_receipt(
            "forged", resource="search", action="execute",
            principal_id="alice", execution_id="exec-1", now=NOW))

    def test_receipt_single_use_and_bound_to_decision(self):
        allow = self.service.evaluate(
            GOV_CTX, kind="tool", resource="search", action="execute",
            parameters=("query",), now=NOW)
        self.assertFalse(self.service.consume_receipt(
            allow.receipt, resource="search", action="execute",
            principal_id="mallory", execution_id="exec-1", now=NOW))
        self.assertTrue(self.service.consume_receipt(
            allow.receipt, resource="search", action="execute",
            principal_id="alice", execution_id="exec-1", now=NOW))
        self.assertFalse(self.service.consume_receipt(
            allow.receipt, resource="search", action="execute",
            principal_id="alice", execution_id="exec-1", now=NOW))

    def test_cognitive_and_evolution_forbidden_denied(self):
        self.assertEqual(self.service.evaluate(
            GOV_CTX, kind="knowledge", resource="knowledge",
            action="wipe", now=NOW).decision, "deny")
        self.assertEqual(self.service.evaluate(
            GOV_CTX, kind="evolution", resource="evolution",
            action="self_rewrite", now=NOW).decision, "deny")


class PipelineIntegrationTests(unittest.TestCase):
    def test_authenticated_pipeline_with_audit_and_no_secret(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        audit = AuditTrailService(AuditTrailConfig(
            store_path=os.path.join(tmp.name, "audit.jsonl")))
        authn = AuthenticationService(verifier, clock=lambda: NOW)
        context = authn.authenticate(
            CredentialPresentation("api_key", "ref:alice"))
        authz = AuthorizationService(policies=[authz_policy()])
        authz.require(
            AuthorizationContext(context.principal_id, authenticated=True),
            Resource("m1", "memory", owner_id="alice"), "read")
        validate_value({"name": "Ana", "age": 30}, InputSecurityConfig())
        governance = GovernanceService(policy=governance_policy())
        decision = governance.evaluate(
            GOV_CTX, kind="tool", resource="search", action="execute",
            parameters=("query",), now=NOW)
        self.assertEqual(decision.decision, "allow")
        self.assertTrue(governance.consume_receipt(
            decision.receipt, resource="search", action="execute",
            principal_id="alice", execution_id="exec-1", now=NOW))
        audit.record("execution_completed", "execute", "execution",
                     "success", resource_id="exec-1",
                     principal_id="alice", execution_id="exec-1",
                     correlation_id="corr-1",
                     metadata={"api_key": FAKE})
        events = audit.query(execution_id="exec-1")
        self.assertEqual(len(events), 1)
        self.assertNotIn(FAKE, json.dumps(events))
        self.assertNotIn(FAKE, str(authn.events()))
        self.assertTrue(audit.verify_chain()["valid"])


class SuiteGateTests(unittest.TestCase):
    def platform(self):
        return SecuritySuitePlatform(
            SecuritySuiteConfig(store_path=""),
            store=JsonlStore(""))

    def declaration(self, **overrides):
        base = {"declared_by": "alice", "approved_by": "bob",
                "declared_at": NOW.isoformat(), "full_suite_passed": True,
                "results": {name: "passed" for name in ALL_SCENARIOS}}
        base.update(overrides)
        return base

    def test_empty_is_insufficient_data(self):
        gate = self.platform().gate(now=NOW)
        self.assertFalse(gate["ready"])
        self.assertEqual(gate["status"], "insufficient data")

    def test_complete_declaration_ready(self):
        platform = self.platform()
        gate = platform.declare(self.declaration())
        # declare() gates against wall clock; re-gate at declaration time.
        self.assertTrue(platform.gate(now=NOW)["ready"])
        self.assertEqual(platform.gate(now=NOW)["passed"],
                         len(ALL_SCENARIOS))
        self.assertIn("disclaimer", gate)

    def test_missing_failed_self_approval_and_stale_block(self):
        platform = self.platform()
        results = {name: "passed" for name in ALL_SCENARIOS}
        results.pop(ALL_SCENARIOS[0])
        platform.declare(self.declaration(results=results))
        self.assertFalse(platform.gate(now=NOW)["ready"])
        results = {name: "passed" for name in ALL_SCENARIOS}
        results[ALL_SCENARIOS[0]] = "failed"
        platform.declare(self.declaration(results=results))
        self.assertFalse(platform.gate(now=NOW)["ready"])
        platform.declare(self.declaration(approved_by="alice"))
        self.assertFalse(platform.gate(now=NOW)["ready"])
        platform.declare(self.declaration(
            declared_at=(NOW - timedelta(days=365)).isoformat()))
        self.assertFalse(platform.gate(now=NOW)["ready"])

    def test_unknown_scenario_and_secret_field_rejected(self):
        platform = self.platform()
        with self.assertRaises(ValueError):
            platform.declare(self.declaration(
                results={"not_a_scenario": "passed"}))
        with self.assertRaises(ValueError):
            platform.declare({**self.declaration(), "api_key": FAKE})


if __name__ == "__main__":
    unittest.main()
