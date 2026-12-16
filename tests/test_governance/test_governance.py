"""Tests for tool & cognitive governance (issue #98)."""
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.governance.config import GovernanceConfig  # noqa: E402
from src.governance.core import (  # noqa: E402
    CognitivePolicy, EvolutionPolicy, GovernanceContext, GovernancePolicy,
    GovernanceRule, GovernanceService, ToolPolicy)
from src.governance.platform import (  # noqa: E402
    REQUIRED_CAPABILITIES, GovernancePlatform)
from src.governance.store import GovernanceStore  # noqa: E402

NOW = datetime(2026, 12, 6, tzinfo=timezone.utc)
CTX = GovernanceContext(principal_id="vagner", authenticated=True,
                        execution_id="exec-1", correlation_id="corr-1",
                        roles=("operator",))


def make_policy(**overrides):
    base = dict(
        policy_id="gov-1", version="1", declared_by="a", approved_by="b",
        declared_at=NOW.isoformat(),
        rules=(GovernanceRule("r1", "allow", "search", ("execute",),
                              roles=("operator",)),
               GovernanceRule("r2", "allow", "memory", ("read",)),
               GovernanceRule("r3", "allow", "knowledge", ("read",)),
               GovernanceRule("r4", "allow", "learning", ("read",)),
               GovernanceRule("r5", "allow", "cognitive", ("read",))),
        tool_policies=(ToolPolicy(
            "search", risk_level="low", allowed_parameters=("query",),
            max_executions_per_execution=2, max_per_window=3),),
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
    base.update(overrides)
    return GovernancePolicy(**base)


class GovernanceTests(unittest.TestCase):
    def service(self, **overrides):
        return GovernanceService(policy=make_policy(**overrides))

    def test_allow_explicit_tool(self):
        d = self.service().evaluate(CTX, kind="tool", resource="search",
                                    action="execute",
                                    parameters=("query",), now=NOW)
        self.assertEqual(d.decision, "allow")
        self.assertTrue(d.receipt)
        self.assertEqual(d.execution_id, "exec-1")

    def test_deny_by_default_no_rule(self):
        d = self.service().evaluate(CTX, kind="tool", resource="search",
                                    action="export", now=NOW)
        self.assertEqual(d.decision, "deny")
        self.assertTrue(d.violation)

    def test_unknown_tool_denied(self):
        d = self.service().evaluate(CTX, kind="tool", resource="shell",
                                    action="execute", now=NOW)
        self.assertEqual(d.decision, "deny")

    def test_unauthenticated_denied(self):
        ctx = GovernanceContext(principal_id="", authenticated=False)
        d = self.service().evaluate(ctx, kind="tool", resource="search",
                                    action="execute", now=NOW)
        self.assertEqual(d.decision, "deny")

    def test_no_policy_denied(self):
        d = GovernanceService().evaluate(CTX, kind="tool",
                                         resource="search",
                                         action="execute", now=NOW)
        self.assertEqual(d.decision, "deny")

    def test_forbidden_operation_denied(self):
        d = self.service().evaluate(CTX, kind="tool", resource="search",
                                    action="delete", now=NOW)
        self.assertEqual((d.decision, d.risk_level), ("deny", "critical"))

    def test_undeclared_parameter_denied(self):
        d = self.service().evaluate(CTX, kind="tool", resource="search",
                                    action="execute",
                                    parameters=("path",), now=NOW)
        self.assertEqual(d.decision, "deny")

    def test_secret_parameter_rejected(self):
        d = self.service().evaluate(CTX, kind="tool", resource="search",
                                    action="execute",
                                    parameters=("api_key",), now=NOW)
        self.assertEqual(d.decision, "deny")

    def test_wildcard_allow_rejected(self):
        with self.assertRaises(ValueError):
            GovernanceRule("x", "allow", "*")

    def test_high_risk_tool_requires_approval(self):
        svc = self.service(tool_policies=(ToolPolicy(
            "search", risk_level="high", allowed_parameters=("query",)),))
        d = svc.evaluate(CTX, kind="tool", resource="search",
                         action="execute", parameters=("query",), now=NOW)
        self.assertEqual(d.decision, "require_approval")

    def test_execution_limit(self):
        svc = self.service()
        for _ in range(2):
            svc.evaluate(CTX, kind="tool", resource="search",
                         action="execute", parameters=("query",), now=NOW)
        d = svc.evaluate(CTX, kind="tool", resource="search",
                         action="execute", parameters=("query",), now=NOW)
        self.assertEqual(d.decision, "deny")
        self.assertIn("limit", d.reason)

    def test_cognitive_modify_requires_approval(self):
        d = self.service().evaluate(CTX, kind="memory", resource="memory",
                                    action="modify", now=NOW)
        self.assertEqual(d.decision, "require_approval")

    def test_cognitive_forbidden_denied(self):
        d = self.service().evaluate(CTX, kind="knowledge",
                                    resource="knowledge", action="wipe",
                                    now=NOW)
        self.assertEqual(d.decision, "deny")

    def test_evolution_requires_approval_by_default(self):
        d = self.service().evaluate(CTX, kind="evolution",
                                    resource="evolution", action="adapt",
                                    now=NOW)
        self.assertEqual(d.decision, "require_approval")

    def test_override_rules(self):
        svc = self.service()
        d = svc.evaluate(CTX, kind="evolution", resource="evolution",
                         action="adapt", now=NOW)
        with self.assertRaises(ValueError):
            svc.override(CTX, d, approver="vagner", reason="ok", now=NOW)
        approved = svc.override(CTX, d, approver="reviewer",
                                reason="reviewed", now=NOW)
        self.assertEqual(approved.decision, "allow")
        denied = svc.evaluate(CTX, kind="tool", resource="shell",
                              action="execute", now=NOW)
        with self.assertRaises(ValueError):
            svc.override(CTX, denied, approver="reviewer", reason="ok",
                         now=NOW)

    def test_receipt_bypass_prevention(self):
        svc = self.service()
        d = svc.evaluate(CTX, kind="tool", resource="search",
                         action="execute", parameters=("query",), now=NOW)
        self.assertFalse(svc.consume_receipt(
            "forged", resource="search", action="execute",
            principal_id="vagner", execution_id="exec-1", now=NOW))
        self.assertTrue(svc.consume_receipt(
            d.receipt, resource="search", action="execute",
            principal_id="vagner", execution_id="exec-1", now=NOW))
        self.assertFalse(svc.consume_receipt(  # single use
            d.receipt, resource="search", action="execute",
            principal_id="vagner", execution_id="exec-1", now=NOW))

    def test_receipt_expiry(self):
        svc = self.service()
        d = svc.evaluate(CTX, kind="tool", resource="search",
                         action="execute", parameters=("query",), now=NOW)
        later = NOW + timedelta(hours=1)
        self.assertFalse(svc.consume_receipt(
            d.receipt, resource="search", action="execute",
            principal_id="vagner", execution_id="exec-1", now=later))

    def test_store_roundtrip_no_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "gov.jsonl")
            svc = GovernanceService(policy=make_policy(),
                                    store=GovernanceStore(path))
            svc.evaluate(CTX, kind="tool", resource="search",
                         action="execute", parameters=("query",), now=NOW)
            with open(path, encoding="utf-8") as handle:
                content = handle.read()
            self.assertNotIn("receipt", content)
            loaded = GovernanceStore(path).load()
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0].decision, "allow")

    def test_gate_insufficient_data_and_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            platform = GovernancePlatform(GovernanceConfig(
                store_path=os.path.join(tmp, "gov.jsonl")))
            self.assertEqual(platform.gate(now=NOW)["status"],
                             "insufficient data")
            payload = {
                "declared_by": "a", "approved_by": "b",
                "declared_at": NOW.isoformat(),
                "capabilities": list(REQUIRED_CAPABILITIES),
                "policy": {
                    "policy_id": "gov-1", "version": "1",
                    "declared_by": "a", "approved_by": "b",
                    "declared_at": NOW.isoformat(),
                    "rules": [{"rule_id": "r1", "effect": "allow",
                               "resource": "search",
                               "actions": ["execute"]}],
                    "tool_policies": [{"tool": "search",
                                       "risk_level": "low"}],
                    "cognitive_policies": [
                        {"category": c, "allowed_actions": ["read"]}
                        for c in ("learning", "knowledge", "memory",
                                  "cognitive")],
                    "evolution_policy": {"risk_level": "high"}}}
            self.assertTrue(platform.declare(payload)["ready"])


if __name__ == "__main__":
    unittest.main()
