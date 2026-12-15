import unittest
from src.multi_environment.catalog import MultiEnvironment
class TestMultiEnvironment(unittest.TestCase):
    def test_register_and_isolation(self):
        m=MultiEnvironment()
        self.assertEqual(m.register_config("development",{"debug":True},"v1")["version"],"v1")
        self.assertEqual(m.register_config("development",{"production_access":True},"v2")["decision"],"denied")
        self.assertEqual(m.register_config("testing",{"depends_on_production":True},"v1")["decision"],"denied")
        self.assertEqual(m.register_config("bogus",{"a":1},"v1")["status"],"insufficient_data")
    def test_secret_rejected(self):
        m=MultiEnvironment()
        self.assertEqual(m.register_config("staging",{"k":"password=<redacted>"},"v1")["status"],"rejected_secret")
    def test_validate_and_drift(self):
        m=MultiEnvironment(); m.register_config("staging",{"a":1,"b":2},"v1")
        self.assertEqual(m.validate("staging",required=("a","c"))["decision"],"blocked")
        self.assertEqual(m.validate("staging",required=("a",))["decision"],"allowed")
        self.assertEqual(m.drift("staging",{"a":1},{"a":2,"b":3})["drift"],["a","b"])
        self.assertEqual(m.validate("production")["status"],"insufficient_data")
    def test_promotion_order_gates_approval(self):
        m=MultiEnvironment(); gates=("validation","security","test","compliance","approval")
        self.assertEqual(m.promote("development","staging",gates)["decision"],"denied")
        self.assertEqual(m.promote("development","testing",("test",))["decision"],"blocked")
        self.assertEqual(m.promote("staging","production",gates)["decision"],"blocked")
        self.assertEqual(m.promote("staging","production",gates,approved=True)["target"],"production")
    def test_secret_policy(self):
        m=MultiEnvironment()
        self.assertEqual(m.secret_policy("production")["decision"],"denied")
        r=m.secret_policy("production",external=True,distinct_per_environment=True,rotation_days=90)
        self.assertFalse(r["in_git"]); self.assertFalse(r["in_logs"])
    def test_rollback_and_artifact(self):
        m=MultiEnvironment(); m.register_config("production",{"a":1},"v1")
        self.assertEqual(m.rollback_config("production","v9",approved=True)["decision"],"blocked")
        self.assertEqual(m.rollback_config("production","v1")["decision"],"blocked")
        self.assertEqual(m.rollback_config("production","v1",approved=True)["rollback_to"],"v1")
        a=m.artifact(); self.assertIn("production",a["environments"]); self.assertFalse(a["secrets_in_artifact"])
if __name__=="__main__": unittest.main()
