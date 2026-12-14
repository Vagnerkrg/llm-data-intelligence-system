"""Tests for CI/CD gate inventory/validation (issue #123)."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.cicd_gates.config import REQUIRED_GATES, CicdConfig
from src.cicd_gates.inventory import analyze_workflow_text
from src.cicd_gates.platform import CicdGatesPlatform

WORKFLOW = """name: CI/CD
on:
  push:
    branches: [main]
  pull_request:
    branches: [main]
permissions:
  contents: read
jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: python -m compileall -q src
  test:
    needs: lint
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: pytest tests -q
  build:
    needs: [test]
    runs-on: ubuntu-latest
    steps:
      - run: docker build -t app:${{ github.sha }} .
  deploy-production:
    needs: build
    environment: production
    env:
      LLM_API_KEY: ${{ secrets.LLM_API_KEY }}
    steps:
      - run: python scripts/deploy.py --confirm-production
"""


def full_spec(**overrides):
    spec = {"gates": [{"id": g, "mode": "blocking"} for g in REQUIRED_GATES],
            "production_approval_declared": True}
    spec.update(overrides)
    return spec


def platform(tmp):
    return CicdGatesPlatform(CicdConfig(store_path=os.path.join(tmp, "a.jsonl")))


class TestCicdGates(unittest.TestCase):
    def test_no_declaration_is_insufficient_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = platform(tmp).validate({})
        self.assertEqual(result["verdict"], "insufficient data")

    def test_full_declaration_and_workflow_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = platform(tmp).validate(
                {"spec": full_spec(), "workflow_text": WORKFLOW})
        self.assertEqual(result["verdict"], "ready")
        self.assertEqual(result["cost"], 0.0)

    def test_missing_gate_blocks(self):
        spec = full_spec()
        spec["gates"] = [g for g in spec["gates"] if g["id"] != "secret_scanning"]
        with tempfile.TemporaryDirectory() as tmp:
            result = platform(tmp).validate({"spec": spec})
        self.assertEqual(result["verdict"], "blocked")
        self.assertTrue(any(f["code"] == "gate_missing"
                            for f in result["findings"]))

    def test_advisory_gate_blocks_by_default(self):
        spec = full_spec()
        for gate in spec["gates"]:
            if gate["id"] == "dependency_audit":
                gate["mode"] = "advisory"
        with tempfile.TemporaryDirectory() as tmp:
            result = platform(tmp).validate({"spec": spec})
        self.assertEqual(result["verdict"], "blocked")
        self.assertTrue(any(f["code"] == "gate_advisory"
                            for f in result["findings"]))

    def test_advisory_allowed_by_config(self):
        spec = full_spec()
        for gate in spec["gates"]:
            if gate["id"] == "dependency_audit":
                gate["mode"] = "advisory"
        with tempfile.TemporaryDirectory() as tmp:
            plat = CicdGatesPlatform(CicdConfig(
                store_path=os.path.join(tmp, "a.jsonl"),
                allow_advisory_gates=True))
            result = plat.validate({"spec": spec})
        self.assertEqual(result["verdict"], "ready")

    def test_inventory_jobs_needs_and_secret_names(self):
        inv = analyze_workflow_text(WORKFLOW)
        self.assertEqual(inv["job_count"], 4)
        self.assertEqual(inv["jobs"]["build"]["needs"], ["test"])
        self.assertEqual(inv["jobs"]["deploy-production"]["environment"],
                         "production")
        self.assertEqual(inv["secret_ref_names"], ["LLM_API_KEY"])
        self.assertIn("pull_request", inv["triggers"])

    def test_deploy_without_test_or_build_blocks(self):
        workflow = WORKFLOW.replace("needs: build", "needs: lint")
        with tempfile.TemporaryDirectory() as tmp:
            result = platform(tmp).validate(
                {"spec": full_spec(), "workflow_text": workflow})
        codes = {f["code"] for f in result["findings"]}
        self.assertIn("deploy_without_tests", codes)
        self.assertIn("deploy_without_build", codes)

    def test_production_approval_must_be_declared(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = platform(tmp).validate(
                {"spec": full_spec(production_approval_declared=False),
                 "workflow_text": WORKFLOW})
        self.assertTrue(any(f["code"] == "production_approval_undeclared"
                            for f in result["findings"]))

    def test_literal_secret_flagged_by_name_only(self):
        workflow = WORKFLOW + "\n      API_TOKEN: abc123literal\n"
        inv = analyze_workflow_text(workflow)
        self.assertIn("API_TOKEN", inv["literal_secret_names"])
        self.assertNotIn("abc123literal", str(inv))

    def test_secret_value_field_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                platform(tmp).validate({"spec": {"secret_value": "x"}})

    def test_write_all_and_pr_target_block(self):
        workflow = ("on:\n  pull_request_target:\npermissions: write-all\n"
                    "jobs:\n  test:\n    steps:\n      - run: pytest\n")
        with tempfile.TemporaryDirectory() as tmp:
            result = platform(tmp).validate(
                {"spec": full_spec(), "workflow_text": workflow})
        codes = {f["code"] for f in result["findings"]}
        self.assertIn("permissions_write_all", codes)
        self.assertIn("pull_request_target", codes)

    def test_unpinned_action_and_latest_warn_only(self):
        workflow = WORKFLOW.replace("actions/checkout@v4",
                                    "actions/checkout@main")
        with tempfile.TemporaryDirectory() as tmp:
            result = platform(tmp).validate(
                {"spec": full_spec(), "workflow_text": workflow})
        self.assertEqual(result["verdict"], "ready")
        self.assertTrue(any(f["code"] == "action_unpinned"
                            for f in result["findings"]))

    def test_unknown_needs_blocks(self):
        workflow = WORKFLOW.replace("needs: lint", "needs: ghost")
        with tempfile.TemporaryDirectory() as tmp:
            result = platform(tmp).validate(
                {"spec": full_spec(), "workflow_text": workflow})
        self.assertTrue(any(f["code"] == "needs_unknown_job"
                            for f in result["findings"]))

    def test_dashboard_and_store_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            plat = platform(tmp)
            plat.validate({"spec": full_spec()})
            dash = plat.dashboard()
        self.assertEqual(dash["validations_recorded"], 1)
        self.assertEqual(dash["last_verdict"], "ready")


if __name__ == "__main__":
    unittest.main()
