import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__),"..",".."))
from src.cloud_architecture import CloudArchitecturePlatform
from src.cloud_architecture.config import CloudArchitectureConfig
from src.cloud_architecture.models import STRATEGIES

def make():
    tmp=tempfile.mkdtemp()
    return CloudArchitecturePlatform(CloudArchitectureConfig(store_path=os.path.join(tmp,"s.jsonl")))
def dec(i=1,**kw):
    d={"decision_id":f"ADR-{i}","title":"Container strategy","strategy":"container",
       "status":"accepted","declared_by":"owner","decision":"OCI image, reproducible build",
       "tradeoffs":["image size vs portability"],"components":["api"],"environments":["production"]}
    d.update(kw); return d

class TestCloudArchitecture(unittest.TestCase):
    def test_empty_is_insufficient_data(self):
        p=make(); self.assertEqual(p.completeness()["status"],"insufficient data")
        self.assertFalse(p.gate()["allowed"])
    def test_register_and_summary(self):
        p=make(); p.register_decision(dec())
        self.assertEqual(p.summary()["decisions"],1)
    def test_unknown_strategy_rejected(self):
        with self.assertRaises(ValueError): make().register_decision(dec(strategy="nope"))
    def test_accepted_requires_tradeoffs(self):
        with self.assertRaises(ValueError): make().register_decision(dec(tradeoffs=[]))
    def test_provider_specific_requires_abstraction(self):
        with self.assertRaises(ValueError): make().register_decision(dec(provider_specific=True))
    def test_paid_provider_named_rejected(self):
        with self.assertRaises(ValueError): make().register_decision(dec(decision="deploy on AWS"))
    def test_secret_field_rejected(self):
        with self.assertRaises(ValueError): make().register_decision(dec(password="x"))
    def test_accepted_immutable(self):
        p=make(); p.register_decision(dec())
        with self.assertRaises(ValueError): p.register_decision(dec(title="changed"))
    def test_supersede(self):
        p=make(); p.register_decision(dec())
        p.register_decision(dec(2,supersedes="ADR-1"))
        self.assertEqual(p.decisions["ADR-1"].status,"superseded")
    def test_complete_when_all_strategies_accepted(self):
        p=make()
        for i,s in enumerate(STRATEGIES): p.register_decision(dec(i,strategy=s))
        self.assertEqual(p.completeness()["status"],"complete"); self.assertTrue(p.gate()["allowed"])
    def test_replay_from_store(self):
        p=make(); p.register_decision(dec())
        p2=CloudArchitecturePlatform(p.config); self.assertEqual(len(p2.decisions),1)
    def test_cost_zero(self): self.assertEqual(make().summary()["cost"],0.0)
if __name__=="__main__": unittest.main()
