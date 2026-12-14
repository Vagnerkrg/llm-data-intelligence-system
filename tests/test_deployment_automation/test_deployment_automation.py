"""Testes da automação segura de deployment (issue #126)."""
import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.deployment_automation import (AutomationConfig, DeploymentAutomation,
                                       DeploymentRequest, idempotency_key)
from src.deployment_automation.store import DeploymentStore

DIGEST = "sha256:" + "a" * 64
GOOD = "sha256:" + "b" * 64

def req(**kw):
    base = dict(environment="staging", image="llm-api", image_digest=DIGEST,
                commit_sha="abc1234", requested_by="vagner", validated=True,
                validated_in="development", previous_known_good_digest=GOOD)
    base.update(kw); return DeploymentRequest(**base)

def platform(tmp):
    cfg = AutomationConfig(store_path=str(Path(tmp) / "d.jsonl"))
    return DeploymentAutomation(cfg, DeploymentStore(cfg.store_path))

class TestDeploymentAutomation(unittest.TestCase):
    def test_idempotency_key_stable(self):
        self.assertEqual(idempotency_key("staging", DIGEST, "abc1234"),
                         idempotency_key("staging", DIGEST, "abc1234"))
        self.assertNotEqual(idempotency_key("staging", DIGEST, "abc1234"),
                            idempotency_key("production", DIGEST, "abc1234"))

    def test_unvalidated_artifact_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = platform(tmp).plan(req(validated=False))
            self.assertEqual(r["status"], "rejected")

    def test_mutable_digest_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = platform(tmp).plan(req(image_digest="latest"))
            self.assertEqual(r["status"], "rejected")

    def test_production_requires_approval_and_staging_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = platform(tmp)
            r = p.plan(req(environment="production", validated_in="development"))
            self.assertEqual(r["status"], "rejected")
            r = p.plan(req(environment="production", validated_in="staging",
                           approval={"approver": "vagner", "change_id": "CHG-1"}))
            self.assertEqual(r["status"], "rejected")  # aprovador == solicitante
            r = p.plan(req(environment="production", validated_in="staging",
                           approval={"approver": "reviewer", "change_id": "CHG-1"}))
            self.assertEqual(r["status"], "planned")

    def test_dry_run_default_and_rollback_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = platform(tmp).plan(req())
            self.assertTrue(r["plan"]["dry_run"])
            self.assertTrue(r["plan"]["rollback_steps"])

    def test_concurrency_conflict_same_environment(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = platform(tmp)
            self.assertEqual(p.plan(req())["status"], "planned")
            other = req(image_digest="sha256:" + "c" * 64, commit_sha="def5678")
            self.assertEqual(p.plan(other)["status"], "conflict")

    def test_dry_run_needs_evidence_and_retries_are_bounded(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = platform(tmp)
            key = p.plan(req())["plan"]["key"]
            self.assertEqual(p.execute_dry_run(key, {})["status"], "verifying")
            self.assertEqual(p.execute_dry_run(key, {})["status"], "verifying")
            self.assertEqual(p.execute_dry_run(key, {})["status"], "failed")
            # terminal: idempotente, não roda de novo
            self.assertEqual(p.execute_dry_run(key, {})["status"], "already_recorded")

    def test_dry_run_succeeds_with_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = platform(tmp)
            key = p.plan(req())["plan"]["key"]
            r = p.execute_dry_run(key, {"health_validation": True, "smoke_tests": True})
            self.assertEqual(r["status"], "succeeded")
            self.assertEqual(p.status()["deployments"], 1)

    def test_cancel_releases_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = platform(tmp)
            key = p.plan(req())["plan"]["key"]
            self.assertEqual(p.cancel(key, "vagner")["status"], "cancelled")
            other = req(image_digest="sha256:" + "c" * 64, commit_sha="def5678")
            self.assertEqual(p.plan(other)["status"], "planned")

    def test_status_insufficient_data_when_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(platform(tmp).status()["status"], "insufficient data")

    def test_pre_check_failure_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = platform(tmp).plan(req(pre_checks={"security_scan": False}))
            self.assertEqual(r["status"], "rejected")

if __name__ == "__main__":
    unittest.main()
