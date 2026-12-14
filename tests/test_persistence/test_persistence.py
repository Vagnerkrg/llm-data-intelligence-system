"""Tests for data & persistence architecture (issue #134)."""
import hashlib
import unittest

from src.persistence.config import PersistenceConfig
from src.persistence.integrity import validate_manifest, write_policy
from src.persistence.partitioning import assess_partitioning
from src.persistence.platform import PersistencePlatform
from src.persistence.retention import lifecycle_plan
from src.persistence.schema_evolution import check_evolution
from src.persistence.taxonomy import assess_taxonomy, validate_profile

GOOD = {
    "data_type": "execution_history", "consistency": "strong",
    "durability": "persistent", "critical": True, "backup": True,
    "sensitivity": "internal", "retention_days": 365,
    "archive_after_days": 90,
    "partitioning": {"strategy": "time", "key": "created_at"},
    "write_timeout_ms": 5000, "write_max_retries": 2,
    "idempotent_writes": True,
}


class TaxonomyTests(unittest.TestCase):
    def test_good_profile_ok(self):
        self.assertEqual(validate_profile(GOOD), [])

    def test_unknown_type(self):
        self.assertTrue(validate_profile({"data_type": "nope"}))

    def test_critical_without_backup(self):
        p = {**GOOD, "backup": False}
        self.assertTrue(any("backup" in v
                            for v in validate_profile(p)))

    def test_cache_never_source_of_truth(self):
        p = {"data_type": "ephemeral_cache",
             "consistency": "eventual", "source_of_truth": True}
        self.assertTrue(validate_profile(p))

    def test_append_only_not_mutable(self):
        p = {**GOOD, "mutable": True}
        self.assertTrue(validate_profile(p))

    def test_sensitive_requires_encryption(self):
        p = {**GOOD, "sensitivity": "restricted"}
        self.assertTrue(any("encryption" in v
                            for v in validate_profile(p)))

    def test_empty_is_insufficient_data(self):
        result = assess_taxonomy([])
        self.assertEqual(result["status"], "insufficient data")
        self.assertIn("transactional", result["missing_data_types"])


class RetentionTests(unittest.TestCase):
    def test_lifecycle_steps(self):
        plan = lifecycle_plan(GOOD)
        self.assertEqual(plan["status"], "ok")
        self.assertEqual([s["stage"] for s in plan["steps"]],
                         ["hot", "archive", "delete"])
        self.assertTrue(plan["steps"][-1]["approval_required"])
        self.assertFalse(plan["steps"][-1]["executed"])

    def test_unknown_retention_honest(self):
        plan = lifecycle_plan({"data_type": "observability"})
        self.assertEqual(plan["status"], "insufficient data")

    def test_archive_after_retention_invalid(self):
        plan = lifecycle_plan({**GOOD, "archive_after_days": 400})
        self.assertEqual(plan["status"], "violations")

    def test_legal_hold_blocks_deletion(self):
        plan = lifecycle_plan({**GOOD, "legal_hold": True})
        self.assertTrue(plan["steps"][-1]["blocked_by_legal_hold"])


class PartitioningTests(unittest.TestCase):
    def test_hot_partition_detected_from_declared_samples(self):
        p = {**GOOD, "partitioning": {
            "strategy": "hash", "key": "id",
            "distribution": {"a": 90, "b": 10}}}
        result = assess_partitioning(p)
        self.assertEqual(result["status"], "violations")
        self.assertEqual(result["hot_partition"]["share"], 0.9)

    def test_no_samples_no_invented_hot_partition(self):
        result = assess_partitioning(GOOD)
        self.assertEqual(result["hot_partition"], "insufficient data")

    def test_strategy_without_key_invalid(self):
        p = {**GOOD, "partitioning": {"strategy": "time"}}
        self.assertEqual(assess_partitioning(p)["status"],
                         "violations")


class SchemaEvolutionTests(unittest.TestCase):
    def test_additive_compatible(self):
        result = check_evolution(
            {"version": "1.0.0", "fields": {"id": "int"}},
            {"version": "1.1.0",
             "fields": {"id": "int", "note": "str"}})
        self.assertTrue(result["compatible"])
        self.assertEqual(result["status"], "ok")

    def test_removal_needs_major_and_plan(self):
        result = check_evolution(
            {"version": "1.0.0", "fields": {"id": "int", "x": "str"}},
            {"version": "1.1.0", "fields": {"id": "int"}})
        self.assertEqual(result["status"], "violations")
        self.assertEqual(len(result["violations"]), 2)

    def test_breaking_with_major_and_plan_ok(self):
        result = check_evolution(
            {"version": "1.0.0", "fields": {"id": "int", "x": "str"}},
            {"version": "2.0.0", "fields": {"id": "int"},
             "transition_plan": "dual-write then contract"})
        self.assertEqual(result["status"], "ok")


class IntegrityTests(unittest.TestCase):
    def test_manifest_ok_and_mismatch(self):
        digest = hashlib.sha256(b"abc").hexdigest()
        ok = validate_manifest(
            [{"id": 1, "sha256": digest, "actual_sha256": digest}])
        self.assertEqual(ok["status"], "ok")
        bad = validate_manifest(
            [{"id": 1, "sha256": digest,
              "actual_sha256": "0" * 64}])
        self.assertEqual(bad["status"], "violations")

    def test_retry_requires_idempotency(self):
        p = {**GOOD, "idempotent_writes": False}
        self.assertEqual(write_policy(p)["status"], "violations")


class PlatformTests(unittest.TestCase):
    def test_dashboard_ok_and_empty_honest(self):
        platform = PersistencePlatform(PersistenceConfig(
            data_dir="/tmp/persistence-test", profiles=[GOOD]))
        self.assertEqual(platform.dashboard()["status"], "ok")
        empty = PersistencePlatform(PersistenceConfig(
            data_dir="/tmp/persistence-test", profiles=[]))
        self.assertEqual(empty.dashboard()["status"],
                         "insufficient data")
        self.assertEqual(empty.dashboard()["cost_monthly"], 0.0)


if __name__ == "__main__":
    unittest.main()
