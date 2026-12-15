import unittest
from src.performance_capacity.catalog import PerformanceCapacity
class TestPerformanceCapacity(unittest.TestCase):
    def test_capacity_states_and_margin(self):
        p=PerformanceCapacity(safe_capacity=70,maximum_capacity=100)
        self.assertEqual(p.capacity_state(50)["state"],"safe")
        self.assertEqual(p.capacity_state(80)["state"],"warning")
        self.assertEqual(p.capacity_state(95)["state"],"saturated")
        self.assertEqual(p.capacity_state(100)["state"],"critical")
        self.assertEqual(p.capacity_state()["status"],"insufficient_data")
        self.assertEqual(p.capacity_state(10,evidence="api_key=x")["status"],"rejected_secret")
    def test_limits_alert(self):
        p=PerformanceCapacity(concurrency_limit=10,queue_limit=5,provider_limit=100)
        self.assertTrue(p.limits_check(concurrency=11,queue=1,provider=1)["alert"])
        self.assertEqual(p.limits_check(concurrency=1)["checks"]["queue"],"insufficient_data")
    def test_scaling_cooldown_min_max(self):
        p=PerformanceCapacity(min_instances=1,max_instances=3,cooldown_seconds=300)
        self.assertEqual(p.scaling_decision(0.9,1,now=0)["action"],"scale_up")
        self.assertEqual(p.scaling_decision(0.9,2,now=10)["reason"],"cooldown")
        self.assertEqual(p.scaling_decision(0.1,2,now=400)["action"],"scale_down")
        self.assertEqual(p.scaling_decision(0.9,3,now=800)["action"],"hold")
    def test_bottleneck_by_cognitive_stage(self):
        p=PerformanceCapacity(); self.assertEqual(p.bottleneck()["status"],"insufficient_data")
        p.record_sample(100,stage_latency={"reasoning":80,"tools":20})
        p.record_sample(120,stage_latency={"reasoning":90,"memory":10})
        self.assertEqual(p.bottleneck()["bottleneck_stage"],"reasoning")
        self.assertEqual(p.record_sample(1,stage_latency={"unknown":1})["status"],"insufficient_data")
    def test_baseline_regression_blocks(self):
        p=PerformanceCapacity()
        for lat in (10,10,10,10): p.record_sample(lat)
        p.set_baseline()
        for lat in (100,100,100,100): p.record_sample(lat,error=True)
        r=p.regression_check(); self.assertTrue(r["regression"]); self.assertTrue(r["block_critical_release"])
    def test_test_plan_and_artifact(self):
        p=PerformanceCapacity(safe_capacity=70,maximum_capacity=100)
        self.assertEqual(p.test_plan("stress","production")["decision"],"denied")
        self.assertEqual(p.test_plan("load","staging")["decision"],"allowed")
        self.assertEqual(p.test_plan("bogus","staging")["status"],"insufficient_data")
        self.assertIn("capacity",p.artifact()["dashboards"]); self.assertFalse(p.artifact()["secrets_in_artifact"])
if __name__=="__main__": unittest.main()
