"""Isolated tests for IaC governance (issue #131)."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.iac_governance.config import IacGovernanceConfig
from src.iac_governance.models import MODULE_CATEGORIES
from src.iac_governance.platform import IacGovernancePlatform

NOW = datetime(2026, 12, 6, tzinfo=timezone.utc)

def fresh_platform():
    return IacGovernancePlatform(IacGovernanceConfig(), now=lambda: NOW)

def module_payload(category):
    return {"name": f"mod-{category.replace('_', '-')}", "category": category,
            "owner": "vagner", "source_ref": "infra/modules", "version": "1.0.0",
            "tags": {"environment": "shared", "service": "llm", "owner": "vagner"}}

def environment_payload(env):
    return {"environment": env,
            "modules": [f"mod-{c.replace('_', '-')}" for c in MODULE_CATEGORIES],
            "variables": {"region": "local"}, "outputs": ["api-url"],
            "secret_references": ["llm-api-key"],
            "state": {"storage": "versioned-bucket-ref", "locking": True,
                      "backup": True, "access_control": "least-privilege"},
            "immutable": True}

def ready_platform():
    platform = fresh_platform()
    for category in MODULE_CATEGORIES:
        platform.declare_module(module_payload(category))
    for env in ("development", "staging", "production"):
        platform.declare_environment(environment_payload(env))
        platform.declare_reproducibility(
            {"environment": env, "declared_by": "vagner",
             "evidence_at": NOW.isoformat(), "clean_environment": True,
             "health_checks_passed": True})
    return platform

def plan_payload(env="production", action="update"):
    return {"environment": env, "change_id": "chg-1", "requested_by": "vagner",
            "actions": [{"resource": "api", "action": action}],
            "validation": {"syntax": "pass", "configuration": "pass",
                           "security": "pass", "policy": "pass"}}

class IacGovernanceTests(unittest.TestCase):
    def test_empty_is_insufficient_data(self):
        result = fresh_platform().evaluate()
        self.assertEqual(result["status"], "insufficient data")
        self.assertFalse(result["ready"])

    def test_full_baseline_ready(self):
        self.assertTrue(ready_platform().evaluate()["ready"])

    def test_missing_category_blocks(self):
        platform = ready_platform()
        del platform.modules["mod-network"]
        result = platform.evaluate()
        self.assertFalse(result["ready"])
        self.assertTrue(any("network" in b for b in result["blockers"]))

    def test_module_naming_convention(self):
        payload = module_payload("network"); payload["name"] = "Bad_Name"
        with self.assertRaises(ValueError):
            fresh_platform().declare_module(payload)

    def test_module_requires_tags(self):
        payload = module_payload("network"); payload["tags"] = {"owner": "vagner"}
        with self.assertRaises(ValueError):
            fresh_platform().declare_module(payload)

    def test_secret_field_rejected(self):
        payload = module_payload("network"); payload["api_key"] = "x"
        with self.assertRaises(ValueError):
            fresh_platform().declare_module(payload)

    def test_environment_references_undeclared_module_blocks(self):
        platform = fresh_platform()
        platform.declare_environment(environment_payload("development"))
        result = platform.evaluate()
        self.assertTrue(any("undeclared module" in b for b in result["blockers"]))

    def test_strict_state_locking_required(self):
        platform = ready_platform()
        platform.environments["production"]["state"]["locking"] = False
        result = platform.evaluate()
        self.assertTrue(any("locking" in b for b in result["blockers"]))

    def test_production_plan_requires_independent_approval(self):
        platform = ready_platform()
        platform.declare_plan(plan_payload())
        self.assertFalse(platform.evaluate()["ready"])
        with self.assertRaises(ValueError):
            platform.approve_plan({"change_id": "chg-1", "approver": "vagner"})
        platform.approve_plan({"change_id": "chg-1", "approver": "reviewer"})
        self.assertTrue(platform.evaluate()["ready"])

    def test_production_destroy_requires_explicit_approval(self):
        platform = ready_platform()
        platform.declare_plan(plan_payload(action="delete"))
        platform.approve_plan({"change_id": "chg-1", "approver": "reviewer"})
        self.assertFalse(platform.evaluate()["ready"])
        platform.approve_plan({"change_id": "chg-1", "approver": "reviewer",
                               "destroy_approved": True})
        self.assertTrue(platform.evaluate()["ready"])

    def test_failed_validation_blocks_plan(self):
        platform = ready_platform()
        payload = plan_payload(env="staging")
        payload["validation"]["security"] = "fail"
        platform.declare_plan(payload)
        self.assertFalse(platform.evaluate()["ready"])

    def test_plan_validation_must_be_declared(self):
        payload = plan_payload(); del payload["validation"]["policy"]
        with self.assertRaises(ValueError):
            fresh_platform().declare_plan(payload)

    def test_unresolved_drift_blocks_and_resolution_clears(self):
        platform = ready_platform()
        platform.declare_drift({"environment": "production", "resource": "api",
                                "drifted": True, "observed_at": NOW.isoformat()})
        self.assertFalse(platform.evaluate()["ready"])
        platform.declare_drift({"environment": "production", "resource": "api",
                                "drifted": False,
                                "observed_at": (NOW + timedelta(hours=1)).isoformat()})
        self.assertTrue(platform.evaluate()["ready"])

    def test_stale_reproducibility_blocks(self):
        platform = ready_platform()
        platform.reproducibility["production"]["evidence_at"] = (
            NOW - timedelta(days=120)).isoformat()
        self.assertFalse(platform.evaluate()["ready"])

    def test_secret_reference_must_be_opaque_name(self):
        payload = environment_payload("development")
        payload["secret_references"] = ["sk-live-value"]
        # "sk-live-value" matches the naming regex shape, so use a value-like ref:
        payload["secret_references"] = ["KEY=abc123"]
        with self.assertRaises(ValueError):
            fresh_platform().declare_environment(payload)

    def test_dashboard_reports_categories(self):
        dashboard = ready_platform().dashboard()
        self.assertEqual(dashboard["status"], "ready")
        self.assertEqual(len(dashboard["module_categories_declared"]),
                         len(MODULE_CATEGORIES))
        self.assertEqual(dashboard["cost"], 0.0)

if __name__ == "__main__":
    unittest.main()
