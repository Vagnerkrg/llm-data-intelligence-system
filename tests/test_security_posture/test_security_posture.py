import tempfile, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from src.security_posture.config import SecurityPostureConfig
from src.security_posture.platform import SecurityPosturePlatform
from src.security_posture.store import SecurityPostureStore

NOW=datetime(2026,12,6,12,0,tzinfo=timezone.utc)
def snap(sid="s1",when=NOW,env="production",bad=False):
    res=[
      {"resource_id":"admin","category":"identity","owner":"vagner","attributes":{"admin_without_mfa":bad,"wildcard_permissions":False}},
      {"resource_id":"edge","category":"network","attributes":{"public_exposure":False,"tls_disabled":False}},
      {"resource_id":"files","category":"storage","attributes":{"public_access":bad,"encryption_at_rest":True}},
      {"resource_id":"db","category":"database","attributes":{"public_endpoint":False,"encryption_at_rest":True,"backups_enabled":True}},
      {"resource_id":"api-c","category":"containers","attributes":{"runs_as_root":False,"privileged":False,"image_pinned_by_digest":True}},
      {"resource_id":"api","category":"api","attributes":{"auth_enabled":True,"rate_limit_enabled":True,"tls_disabled":False}},
      {"resource_id":"svc-secret","category":"secrets","attributes":{"secret_in_plaintext":False,"shared_secret":False}},
      {"resource_id":"app-config","category":"configuration","attributes":{"debug_enabled":bad,"default_credentials":False}},
      {"resource_id":"requests","category":"dependencies","attributes":{"unpinned":False,"unsupported":False}},
    ]
    return {"snapshot_id":sid,"environment":env,"declared_by":"vagner",
            "captured_at":when.isoformat(),"resources":res}
class T(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        cfg=SecurityPostureConfig(store_path=str(Path(self.tmp.name)/"a.jsonl"))
        self.p=SecurityPosturePlatform(config=cfg,now=NOW)
    def tearDown(self): self.tmp.cleanup()
    def test_no_snapshot_insufficient(self):
        self.assertEqual(self.p.assessment()["status"],"insufficient data")
        self.assertTrue(self.p.gate()["blocked"])
    def test_clean_snapshot_allows_and_scores_100(self):
        self.p.record_snapshot(snap())
        self.assertEqual(self.p.assessment()["score"],100.0)
        self.assertEqual(self.p.gate()["decision"],"allow")
    def test_bad_snapshot_findings_block(self):
        self.p.record_snapshot(snap(bad=True))
        d=self.p.dashboard()
        self.assertGreaterEqual(d["by_severity"]["critical"],2)
        self.assertEqual(self.p.gate()["decision"],"block")
        self.assertLess(self.p.assessment()["score"],100)
    def test_secret_value_rejected(self):
        s=snap(); s["resources"][6]["attributes"]["api_key"]="whatever"
        with self.assertRaises(ValueError): self.p.record_snapshot(s)
    def test_secret_looking_value_rejected(self):
        s=snap(); s["resources"][0]["kind"]="ghp_"+"A"*24
        with self.assertRaises(ValueError): self.p.record_snapshot(s)
    def test_duplicate_snapshot_rejected(self):
        self.p.record_snapshot(snap())
        with self.assertRaises(ValueError): self.p.record_snapshot(snap())
    def test_stale_snapshot_insufficient(self):
        self.p.record_snapshot(snap(when=NOW-timedelta(days=10)))
        self.assertEqual(self.p.assessment()["status"],"insufficient data")
    def test_thin_coverage_insufficient(self):
        s=snap(); s["resources"]=s["resources"][:2]; self.p.record_snapshot(s)
        a=self.p.assessment(); self.assertEqual(a["status"],"insufficient data")
        self.assertIn("secrets",a["categories_missing"])
    def test_debug_ignored_in_development(self):
        self.p.record_snapshot(snap(env="development",bad=True))
        rules={f["rule"] for f in self.p.findings_list()["findings"]}
        self.assertNotIn("configuration.debug_enabled",rules)
    def test_stale_access_key_and_vuln_declared(self):
        s=snap(); s["resources"][0]["attributes"]["access_key_age_days"]=200
        s["resources"][8]["attributes"]["known_vulnerability_severity"]="high"
        self.p.record_snapshot(s)
        rules={f["rule"] for f in self.p.findings_list()["findings"]}
        self.assertIn("identity.stale_access_key",rules)
        self.assertIn("dependencies.known_vulnerability",rules)
        self.assertEqual(self.p.dashboard()["vulnerable_dependencies"],1)
    def test_lifecycle_sequential_and_validation(self):
        self.p.record_snapshot(snap(bad=True))
        fid=self.p.findings_list()["findings"][0]["finding_id"]
        with self.assertRaises(ValueError): self.p.transition(fid,"resolved")
        self.p.transition(fid,"triaged")
        with self.assertRaises(ValueError): self.p.transition(fid,"assigned")
        self.p.transition(fid,"assigned",owner="vagner")
        self.p.transition(fid,"remediation"); self.p.transition(fid,"validation")
        with self.assertRaises(ValueError):
            self.p.transition(fid,"resolved",validation_snapshot_id="s1")
        self.p.record_snapshot(snap(sid="s2",when=NOW+timedelta(hours=1)))
        out=self.p.transition(fid,"resolved",validation_snapshot_id="s2")
        self.assertEqual(out["status"],"resolved")
    def test_reopen_when_reappears(self):
        self.p.record_snapshot(snap(bad=True))
        fid=[f for f in self.p.findings_list()["findings"]
             if f["rule"]=="storage.public_access"][0]["finding_id"]
        for st in ("triaged","assigned","remediation","validation"):
            self.p.transition(fid,st,owner="vagner" if st=="assigned" else None)
        self.p.record_snapshot(snap(sid="s2",when=NOW+timedelta(hours=1)))
        self.p.transition(fid,"resolved",validation_snapshot_id="s2")
        self.p.record_snapshot(snap(sid="s3",when=NOW+timedelta(hours=2),bad=True))
        f=[x for x in self.p.findings_list()["findings"] if x["finding_id"]==fid][0]
        self.assertEqual(f["status"],"detected")
    def test_exception_rules(self):
        self.p.record_snapshot(snap(bad=True))
        fid=self.p.findings_list()["findings"][0]["finding_id"]
        base={"finding_id":fid,"reason":"r","compensating_controls":"c",
              "owner":"vagner","approver":"vagner",
              "expires_at":(NOW+timedelta(days=10)).isoformat()}
        with self.assertRaises(ValueError): self.p.record_exception(base)
        base["approver"]="reviewer"
        base["expires_at"]=(NOW+timedelta(days=200)).isoformat()
        with self.assertRaises(ValueError): self.p.record_exception(base)
        base["expires_at"]=(NOW+timedelta(days=10)).isoformat()
        self.p.record_exception(base)
        self.assertEqual(self.p.dashboard()["active_exceptions"],1)
    def test_drift(self):
        self.p.record_snapshot(snap())
        self.p.record_snapshot(snap(sid="s2",when=NOW+timedelta(hours=1),bad=True))
        d=self.p.drift(); self.assertEqual(d["status"],"compared")
        self.assertTrue(d["new_findings"]); self.assertTrue(d["resources_changed"])
    def test_drift_insufficient(self):
        self.assertEqual(self.p.drift()["status"],"insufficient data")
    def test_store_replay(self):
        self.p.record_snapshot(snap(bad=True))
        cfg=SecurityPostureConfig(store_path=self.p.config.store_path)
        p2=SecurityPosturePlatform(config=cfg,now=NOW)
        self.assertEqual(len(p2.findings),len(self.p.findings))
    def test_disclaimer_present(self):
        self.assertIn("does not prove",self.p.dashboard()["disclaimer"])
if __name__=="__main__": unittest.main()
