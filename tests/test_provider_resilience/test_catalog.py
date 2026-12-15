import unittest
from src.provider_resilience.catalog import ProviderResilience

class TestProviderResilience(unittest.TestCase):
    def test_authorize_allowlist_and_sensitive(self):
        p=ProviderResilience(allowed_providers=("groq",),allowed_models=("m1",))
        self.assertEqual(p.authorize("groq","m1")["decision"],"allowed")
        self.assertEqual(p.authorize("x","m1")["reason"],"provider_not_allowed")
        self.assertEqual(p.authorize("groq","m2")["reason"],"model_not_allowed")
        self.assertEqual(p.authorize("groq","m1",sensitive=True)["reason"],"sensitive_data_not_authorized")
        self.assertEqual(p.authorize("groq","m1",evidence="api_key=x")["status"],"rejected_secret")
    def test_route_failover_visible(self):
        p=ProviderResilience()
        self.assertEqual(p.route("a","b",healthy=True)["provider"],"a")
        r=p.route("a","b",healthy=False); self.assertEqual(r["provider"],"b"); self.assertTrue(r["incident_visible"])
        self.assertEqual(p.route("a")["status"],"insufficient_data")
    def test_circuit_breaker_cooldown_half_open_recovery(self):
        p=ProviderResilience(failure_threshold=2,cooldown_seconds=60)
        p.record_result(False,now=0,error="timeout"); r=p.record_result(False,now=1,error="unavailable")
        self.assertEqual(r["circuit"],"open"); self.assertEqual(p.maybe_half_open(now=30)["circuit"],"open")
        self.assertEqual(p.maybe_half_open(now=61)["circuit"],"half_open")
        self.assertEqual(p.record_result(True,now=62)["circuit"],"closed")
    def test_retry_backoff_limit(self):
        p=ProviderResilience(max_retries=2)
        self.assertEqual(p.retry_plan(0)["backoff_seconds"],1); self.assertEqual(p.retry_plan(1)["backoff_seconds"],2)
        self.assertFalse(p.retry_plan(2)["retry"])
    def test_model_change_requires_approval_and_rollback(self):
        p=ProviderResilience(allowed_models=("m1","m2"))
        self.assertEqual(p.model_change("m1","m2")["reason"],"approval_required")
        r=p.model_change("m1","m2",approved=True); self.assertEqual(r["rollback_to"],"m1")
        self.assertEqual(p.model_change("m1","m9",approved=True)["reason"],"model_not_allowed")
    def test_metrics_budget_and_artifact(self):
        p=ProviderResilience(budget=1.0)
        self.assertEqual(p.metrics()["status"],"insufficient_data")
        p.record_result(True,now=1,latency_ms=10,tokens=5,cost=0.6,correlation_id="c",execution_id="e")
        r=p.record_result(False,now=2,error="rate_limit",tokens=5,cost=0.6)
        self.assertTrue(r["budget_alert"]); m=p.metrics(); self.assertEqual(m["availability"],0.5); self.assertEqual(m["tokens"],10)
        self.assertIn("cost",p.artifact()["alerts"]); self.assertFalse(p.artifact()["secrets_in_artifact"])

if __name__=="__main__": unittest.main()
