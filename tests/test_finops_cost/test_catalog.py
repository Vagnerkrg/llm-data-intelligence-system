import unittest
from src.finops_cost.catalog import FinOpsCost
class TestFinOpsCost(unittest.TestCase):
    def test_attribution_owner_and_secret(self):
        f=FinOpsCost()
        self.assertEqual(f.record_cost("compute",10)["status"],"insufficient_data")
        self.assertEqual(f.record_cost("bogus",10,owner="vagner")["status"],"insufficient_data")
        self.assertEqual(f.record_cost("compute",10,owner="vagner",evidence="password=x")["status"],"rejected_secret")
        f.record_cost("compute",10,owner="vagner",environment="production")
        f.record_cost("ai_provider",30,owner="vagner",provider="groq",model="m",input_tokens=100,output_tokens=50,requests=4,user="u1",stage="reasoning")
        self.assertEqual(f.total(),40); self.assertEqual(f.total(category="ai_provider"),30)
    def test_budget_thresholds_policy_audit(self):
        f=FinOpsCost(budgets={"monthly":100,"daily":10},exceeded_policy="throttle")
        self.assertEqual(f.budget_check("monthly",50)["action"],"execute")
        self.assertEqual(f.budget_check("monthly",85)["state"],"warning")
        self.assertEqual(f.budget_check("monthly",97)["state"],"critical")
        r=f.budget_check("monthly",120); self.assertEqual(r["state"],"exceeded"); self.assertEqual(r["action"],"throttle")
        self.assertEqual(f.budget_check("service",1)["status"],"insufficient_data")
        self.assertEqual(len(f.audit),4)
    def test_unit_economics_tokens_stage(self):
        f=FinOpsCost(); self.assertEqual(f.unit_economics()["status"],"insufficient_data")
        f.record_cost("ai_provider",20,owner="v",input_tokens=10,output_tokens=5,requests=2,user="a",stage="tools")
        f.record_cost("storage",20,owner="v",requests=2,user="b",stage="memory")
        u=f.unit_economics()
        self.assertEqual(u["cost_per_request"],10); self.assertEqual(u["cost_per_user"],20)
        self.assertEqual(u["input_tokens"],10); self.assertEqual(u["by_stage"]["tools"],20)
    def test_anomaly_trend_forecast(self):
        f=FinOpsCost()
        self.assertEqual(f.anomaly_check([1,2])["status"],"insufficient_data")
        self.assertTrue(f.anomaly_check([10,10,10,30])["anomaly"])
        self.assertFalse(f.anomaly_check([10,11,12])["anomaly"])
        self.assertEqual(f.forecast([10,20],periods=2)["forecast"],[30,40])
    def test_optimization_never_compromises(self):
        f=FinOpsCost()
        self.assertEqual(f.optimization("idle_detection")["decision"],"allowed")
        self.assertEqual(f.optimization("logging",compromises=("security",))["decision"],"denied")
        self.assertEqual(f.optimization("logging",compromises=("ai_quality",),explicit_decision=True)["decision"],"allowed")
        self.assertEqual(f.optimization("bogus")["status"],"insufficient_data")
    def test_artifact(self):
        f=FinOpsCost(budgets={"monthly":100})
        a=f.artifact(); self.assertIn("budget",a["dashboards"]); self.assertIn("cost_anomaly",a["alerts"])
        self.assertFalse(a["secrets_in_artifact"])
if __name__=="__main__": unittest.main()
