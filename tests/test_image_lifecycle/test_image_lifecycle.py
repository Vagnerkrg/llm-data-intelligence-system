import os,sys,tempfile,unittest
from datetime import datetime,timedelta,timezone
sys.path.insert(0,os.path.join(os.path.dirname(__file__),"..",".."))
from src.image_lifecycle.config import ImageLifecycleConfig
from src.image_lifecycle.platform import ImageLifecyclePlatform
from src.image_lifecycle.policy import (classify_tag,parse_reference,
    promotion_decision,validate_image)
from src.image_lifecycle.retention import retention_plan,rollback_candidates

NOW=datetime(2026,12,6,tzinfo=timezone.utc)
DIGEST="sha256:"+"a"*64
def img(**kw):
    base={"repository":"llm-data-intelligence-system","tag":"1.32.0",
          "digest":DIGEST,"commit_sha":"7fad573f68a687c5251630fbc40fbd17d4911edb",
          "version":"1.32.0","built_at":NOW.isoformat(),
          "environments":["staging"],
          "scan":{"scanner":"declared-scanner","scanned_at":NOW.isoformat(),
                  "critical":0,"high":0,"medium":2,"low":5,
                  "secrets_found":False},
          "provenance":{"builder":"ci","source_ref":"refs/heads/main"}}
    base.update(kw); return base
CFG=ImageLifecycleConfig(store_path="/tmp/none.jsonl")

class TestTags(unittest.TestCase):
    def test_classify(self):
        self.assertEqual(classify_tag("1.32.0"),"release")
        self.assertEqual(classify_tag("v1.32.0"),"release")
        self.assertEqual(classify_tag("sha-7fad573"),"commit")
        self.assertEqual(classify_tag("latest"),"mutable")
        self.assertEqual(classify_tag("-bad"),"invalid")
    def test_parse_reference_digest(self):
        r=parse_reference(f"team/app:1.32.0@{DIGEST}")
        self.assertTrue(r["immutable"]); self.assertEqual(r["tag_kind"],"release")
    def test_parse_reference_invalid(self):
        self.assertIsNone(parse_reference("UPPER/App:latest"))
        self.assertIsNone(parse_reference("app@sha256:xyz"))

class TestValidation(unittest.TestCase):
    def codes(self,image): return {f["code"] for f in validate_image(image,CFG,now=NOW)}
    def test_clean_declared_image(self):
        self.assertEqual(validate_image(img(),CFG,now=NOW),[])
    def test_no_scan_is_unknown_not_clean(self):
        self.assertIn("scan_not_declared",self.codes(img(scan=None)))
    def test_critical_blocks(self):
        s=dict(img()["scan"],critical=1)
        self.assertIn("critical_vulnerabilities",self.codes(img(scan=s)))
    def test_unknown_count_blocks(self):
        s=dict(img()["scan"]); del s["high"]
        self.assertIn("high_count_unknown",self.codes(img(scan=s)))
    def test_secrets_block(self):
        s=dict(img()["scan"],secrets_found=True)
        self.assertIn("secrets_in_image",self.codes(img(scan=s)))
    def test_stale_scan_blocks(self):
        s=dict(img()["scan"],scanned_at=(NOW-timedelta(days=90)).isoformat())
        self.assertIn("scan_stale",self.codes(img(scan=s)))
    def test_mutable_tag_production_blocks(self):
        c=self.codes(img(tag="latest",environments=["production"]))
        self.assertIn("mutable_tag_in_production",c)
    def test_production_requires_digest_and_provenance(self):
        c=self.codes(img(digest=None,provenance=None,environments=["production"]))
        self.assertIn("digest_required_in_production",c)
        self.assertIn("provenance_missing",c)
    def test_sha_tag_mismatch(self):
        self.assertIn("tag_commit_mismatch",self.codes(img(tag="sha-0000000")))

class TestPromotionRetentionRollback(unittest.TestCase):
    def test_promotion_allowed_same_digest(self):
        d=promotion_decision(img(),"production",CFG,now=NOW)
        self.assertEqual(d["decision"],"allowed"); self.assertEqual(d["digest"],DIGEST)
    def test_promotion_blocked_without_digest(self):
        d=promotion_decision(img(digest=None),"staging",CFG,now=NOW)
        self.assertEqual(d["decision"],"blocked")
    def test_retention_empty_insufficient(self):
        self.assertEqual(retention_plan([],CFG,now=NOW)["status"],"insufficient data")
    def test_retention_protects_production_and_release(self):
        old=img(built_at=(NOW-timedelta(days=400)).isoformat(),
                environments=["production"])
        plan=retention_plan([old],CFG,now=NOW)
        self.assertEqual(len(plan["keep"]),1); self.assertEqual(plan["delete_candidates"],[])
    def test_retention_old_dev_candidate(self):
        imgs=[img(tag=f"sha-{i:07d}",commit_sha=f"{i:07d}"+"0"*33,
                  built_at=(NOW-timedelta(days=60+i)).isoformat(),
                  environments=["development"]) for i in range(5)]
        plan=retention_plan(imgs,CFG,now=NOW)
        self.assertTrue(plan["delete_candidates"])
        self.assertGreaterEqual(len(plan["keep"]),CFG.min_keep_per_repository)
    def test_retention_unknown_age_review(self):
        imgs=[img(tag="sha-1111111",commit_sha="1111111"+"0"*33,built_at=None,
                  environments=["development"])]*1
        imgs+= [img(tag=f"sha-{i:07d}",commit_sha=f"{i:07d}"+"0"*33,
                    environments=["development"]) for i in range(3)]
        plan=retention_plan(imgs,CFG,now=NOW)
        self.assertTrue(any("age unknown" in r["reason"] for r in plan["review"]))
    def test_rollback_only_declared_healthy(self):
        imgs=[img(environments=["production"],healthy=True),
              img(tag="1.31.0",version="1.31.0",digest="sha256:"+"b"*64,
                  environments=["production"])]
        r=rollback_candidates(imgs,"llm-data-intelligence-system")
        self.assertEqual(len(r["candidates"]),1)
    def test_rollback_none_insufficient(self):
        self.assertEqual(rollback_candidates([],"app")["status"],"insufficient data")

class TestPlatform(unittest.TestCase):
    def test_dashboard_empty_and_declare(self):
        with tempfile.TemporaryDirectory() as td:
            p=ImageLifecyclePlatform(ImageLifecycleConfig(
                store_path=os.path.join(td,"a.jsonl")))
            self.assertEqual(p.dashboard()["status"],"insufficient data")
            out=p.declare_image(img()); self.assertTrue(out["publishable"])
            self.assertEqual(p.dashboard()["images"],1)
    def test_secret_field_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            p=ImageLifecyclePlatform(ImageLifecycleConfig(
                store_path=os.path.join(td,"a.jsonl")))
            with self.assertRaises(ValueError):
                p.declare_image(img(registry_password="x"))

if __name__=="__main__": unittest.main()
