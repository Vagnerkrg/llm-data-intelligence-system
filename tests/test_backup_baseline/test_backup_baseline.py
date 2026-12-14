import sys, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.backup_baseline import BackupBaselinePlatform, DATA_CLASSES
from src.backup_baseline.config import BackupBaselineConfig
from src.backup_baseline.store import BackupBaselineStore

NOW = datetime(2026, 12, 6, tzinfo=timezone.utc)
SHA = "a" * 64

def platform():
    return BackupBaselinePlatform(
        config=BackupBaselineConfig(store_path=""),
        store=BackupBaselineStore(None), now=lambda: NOW)

def classify_all(p, temporary=("generated_artifacts",)):
    for dc in DATA_CLASSES:
        p.classify({"data_class": dc,
                    "tier": "temporary" if dc in temporary else "critical",
                    "owner": "ops", "declared_by": "vagner"})

def cover(p, dc, **over):
    p.backups = [b for b in p.backups if b["data_class"] != dc]
    p.restore_tests = [t for t in p.restore_tests if t["data_class"] != dc]
    policy = {"data_class": dc, "frequency_hours": 24, "retention_days": 30,
              "rpo_hours": 24, "rto_hours": 4, "storage_kind": "local",
              "encryption_declared": True, "access_control_declared": True,
              "lifecycle_declared": True, "declared_by": "vagner"}
    policy.update(over.get("policy", {})); p.declare_policy(policy)
    backup = {"data_class": dc,
              "created_at": (NOW - timedelta(hours=2)).isoformat(),
              "manifest_sha256": SHA, "verified": True,
              "verified_at": (NOW - timedelta(hours=1)).isoformat(),
              "declared_by": "vagner"}
    backup.update(over.get("backup", {})); p.record_backup(backup)
    test = {"data_class": dc,
            "tested_at": (NOW - timedelta(days=1)).isoformat(),
            "result": "pass", "data_consistency": "pass",
            "declared_by": "vagner"}
    test.update(over.get("test", {})); p.record_restore_test(test)

def full(p):
    classify_all(p)
    for dc in DATA_CLASSES:
        if dc != "generated_artifacts":
            cover(p, dc)
    p.declare_recovery_plan({"declared_by": "vagner", "steps": [
        {"name": "restore_database", "checkpoint": True},
        {"name": "restore_configuration", "depends_on": ["restore_database"]},
        {"name": "health_check", "depends_on": ["restore_configuration"]}]})

class TestBaseline(unittest.TestCase):
    def test_empty_is_insufficient_data(self):
        ev = platform().evaluate()
        self.assertEqual(ev["status"], "insufficient data")
        self.assertFalse(ev["baseline_ready"])

    def test_full_baseline_ready(self):
        p = platform(); full(p)
        ev = p.evaluate()
        self.assertTrue(ev["baseline_ready"], ev["blockers"])
        self.assertEqual(ev["status"], "ready")

    def test_unclassified_blocks(self):
        p = platform()
        p.classify({"data_class": "database", "tier": "critical",
                    "owner": "ops", "declared_by": "v"})
        self.assertIn("memory: not classified", p.evaluate()["blockers"])

    def test_unknown_class_and_tier_rejected(self):
        p = platform()
        with self.assertRaises(ValueError):
            p.classify({"data_class": "nope", "tier": "critical",
                        "owner": "o", "declared_by": "v"})
        with self.assertRaises(ValueError):
            p.classify({"data_class": "database", "tier": "whatever",
                        "owner": "o", "declared_by": "v"})

    def test_frequency_above_rpo_blocks(self):
        p = platform(); full(p)
        cover(p, "database", policy={"frequency_hours": 48})
        self.assertTrue(any("exceeds declared RPO" in b
                            for b in p.evaluate()["blockers"]))

    def test_critical_without_encryption_blocks(self):
        p = platform(); full(p)
        cover(p, "memory", policy={"encryption_declared": False})
        self.assertTrue(any("encryption" in b for b in p.evaluate()["blockers"]))

    def test_unverified_backup_not_valid(self):
        p = platform(); full(p)
        p.record_backup({"data_class": "database",
                         "created_at": NOW.isoformat(),
                         "manifest_sha256": SHA, "verified": False,
                         "declared_by": "v"})
        self.assertTrue(any("not verified" in b for b in p.evaluate()["blockers"]))

    def test_backup_with_secrets_blocks(self):
        p = platform(); full(p)
        cover(p, "configuration", backup={"contains_secrets": True})
        self.assertTrue(any("containing secrets" in b
                            for b in p.evaluate()["blockers"]))

    def test_stale_backup_blocks(self):
        p = platform(); full(p)
        cover(p, "database", backup={
            "created_at": (NOW - timedelta(days=10)).isoformat(),
            "verified_at": (NOW - timedelta(days=10)).isoformat()})
        self.assertTrue(any("stale" in b for b in p.evaluate()["blockers"]))

    def test_missing_restore_test_blocks(self):
        p = platform(); classify_all(p)
        for dc in DATA_CLASSES:
            if dc != "generated_artifacts":
                cover(p, dc)
        p.restore_tests = [t for t in p.restore_tests
                           if t["data_class"] != "knowledge"]
        self.assertTrue(any("restore test" in b for b in p.evaluate()["blockers"]))

    def test_failed_and_stale_restore_test_block(self):
        p = platform(); full(p)
        cover(p, "database", test={"result": "fail"})
        self.assertTrue(any("restore test failed" in b
                            for b in p.evaluate()["blockers"]))
        p2 = platform(); full(p2)
        cover(p2, "database", test={
            "tested_at": (NOW - timedelta(days=200)).isoformat()})
        # latest test is still the fresh one; add only stale scenario:
        p2.restore_tests = [t for t in p2.restore_tests
                            if t["data_class"] != "database"]
        p2.record_restore_test({"data_class": "database",
            "tested_at": (NOW - timedelta(days=200)).isoformat(),
            "result": "pass", "declared_by": "v"})
        self.assertTrue(any("restore test is stale" in b
                            for b in p2.evaluate()["blockers"]))

    def test_temporary_with_policy_is_wasteful(self):
        p = platform(); full(p)
        cover(p, "generated_artifacts")
        self.assertTrue(any("temporary" in b for b in p.evaluate()["blockers"]))

    def test_recovery_order_dependency_enforced(self):
        p = platform()
        with self.assertRaises(ValueError):
            p.declare_recovery_plan({"declared_by": "v", "steps": [
                {"name": "health", "depends_on": ["restore_db"]},
                {"name": "restore_db"}]})

    def test_missing_recovery_plan_blocks(self):
        p = platform(); classify_all(p)
        for dc in DATA_CLASSES:
            if dc != "generated_artifacts":
                cover(p, dc)
        self.assertIn("recovery order/plan not declared",
                      p.evaluate()["blockers"])

    def test_secret_fields_rejected(self):
        p = platform()
        with self.assertRaises(ValueError):
            p.record_backup({"data_class": "database",
                             "created_at": NOW.isoformat(),
                             "manifest_sha256": SHA, "verified": False,
                             "api_key": "x", "declared_by": "v"})

    def test_bad_manifest_rejected(self):
        p = platform()
        with self.assertRaises(ValueError):
            p.record_backup({"data_class": "database",
                             "created_at": NOW.isoformat(),
                             "manifest_sha256": "not-a-hash",
                             "verified": False, "declared_by": "v"})

    def test_store_replay(self):
        import tempfile, os
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "s.jsonl")
            cfg = BackupBaselineConfig(store_path=path)
            p = BackupBaselinePlatform(config=cfg, now=lambda: NOW)
            full(p)
            p2 = BackupBaselinePlatform(config=cfg, now=lambda: NOW)
            self.assertTrue(p2.evaluate()["baseline_ready"])

if __name__ == "__main__":
    unittest.main()
