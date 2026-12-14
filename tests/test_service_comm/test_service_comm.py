"""Tests for service communication policies (issue #133)."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.service_comm.config import ServiceCommConfig
from src.service_comm.contracts import check_contract
from src.service_comm.platform import ServiceCommPlatform
from src.service_comm.registry import discover, validate_registry
from src.service_comm.resilience import (CircuitBreaker, backoff_schedule,
                                        validate_policy)
from src.service_comm.versioning import deprecation_status, is_compatible

SERVICES = [
    {"name": "api", "version": "1.2.0", "visibility": "public",
     "kind": "api", "protocol": "https", "healthy": True,
     "endpoints": [{"name": "ask", "method": "POST",
                    "path": "/api/v1/ask", "version": "1.1.0"}]},
    {"name": "agent-runtime", "version": "2.0.0", "visibility": "private",
     "kind": "agent-runtime", "protocol": "https", "healthy": True,
     "endpoints": [{"name": "run", "method": "POST",
                    "path": "/internal/run", "version": "2.0.0"}]},
    {"name": "database", "version": "1.0.0", "visibility": "private",
     "kind": "database", "protocol": "postgres", "healthy": True,
     "endpoints": []},
]


class RegistryTests(unittest.TestCase):
    def test_empty_is_insufficient_data(self):
        self.assertEqual(validate_registry([])["status"],
                         "insufficient data")

    def test_valid_registry_ok(self):
        self.assertEqual(validate_registry(SERVICES)["status"], "ok")

    def test_database_public_is_violation(self):
        bad = [dict(SERVICES[2], visibility="public")]
        self.assertEqual(validate_registry(bad)["status"], "violations")

    def test_public_http_is_violation(self):
        bad = [dict(SERVICES[0], protocol="http")]
        self.assertEqual(validate_registry(bad)["status"], "violations")

    def test_discover_undeclared(self):
        self.assertEqual(discover(SERVICES, "nope")["status"],
                         "insufficient data")

    def test_discover_incompatible_major(self):
        result = discover(SERVICES, "agent-runtime", "1.0.0")
        self.assertEqual(result["status"], "incompatible")


class ContractTests(unittest.TestCase):
    def test_contract_ok(self):
        result = check_contract(SERVICES, "api", "agent-runtime", "run",
                                "2.0.0", "POST")
        self.assertEqual(result["status"], "ok")
        self.assertFalse(result["idempotent"])

    def test_contract_missing_endpoint_broken(self):
        result = check_contract(SERVICES, "api", "agent-runtime", "nope")
        self.assertEqual(result["status"], "broken")

    def test_contract_undeclared_insufficient(self):
        result = check_contract(SERVICES, "api", "ghost", "run")
        self.assertEqual(result["status"], "insufficient data")


class ResilienceTests(unittest.TestCase):
    def test_policy_requires_timeout(self):
        result = validate_policy({"consumer": "api", "provider": "db"})
        self.assertEqual(result["status"], "violations")

    def test_retry_non_idempotent_violation(self):
        result = validate_policy({"consumer": "api", "provider": "db",
                                  "timeout_ms": 1000, "max_retries": 2,
                                  "idempotent": False})
        self.assertEqual(result["status"], "violations")

    def test_budget_exceeded_violation(self):
        result = validate_policy({"consumer": "api", "provider": "db",
                                  "timeout_ms": 1000, "max_retries": 2,
                                  "idempotent": True,
                                  "total_budget_ms": 2000})
        self.assertEqual(result["status"], "violations")

    def test_backoff_declared(self):
        result = backoff_schedule({"backoff_base_ms": 100,
                                   "max_retries": 3,
                                   "backoff_cap_ms": 250})
        self.assertEqual(result["delays_ms"], [100, 200, 250])

    def test_backoff_undeclared_insufficient(self):
        self.assertEqual(backoff_schedule({})["status"],
                         "insufficient data")

    def test_circuit_breaker_cycle(self):
        cb = CircuitBreaker(failure_threshold=2, reset_timeout_s=30)
        cb.record_failure(now=0)
        self.assertTrue(cb.allow(now=1))
        cb.record_failure(now=1)
        self.assertFalse(cb.allow(now=2))
        self.assertTrue(cb.allow(now=31))  # half-open
        cb.record_success()
        self.assertEqual(cb.state, "closed")


class VersioningPlatformTests(unittest.TestCase):
    def test_compatibility_rules(self):
        self.assertEqual(is_compatible("1.3.0", "1.2.0")["status"],
                         "compatible")
        self.assertEqual(is_compatible("2.0.0", "1.0.0")["status"],
                         "incompatible")
        self.assertEqual(is_compatible(None, "1.0.0")["status"],
                         "insufficient data")

    def test_deprecation_declared_dates(self):
        self.assertEqual(deprecation_status("1.0.0", None, None)["status"],
                         "active")
        self.assertEqual(
            deprecation_status("1.0.0", "2026-01-01", "2026-06-01",
                               today="2026-07-01")["status"], "sunset")

    def test_platform_dashboard_and_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = ServiceCommConfig(data_dir=tmp, services=SERVICES,
                                       policies=[])
            platform = ServiceCommPlatform(config)
            self.assertEqual(platform.dashboard()["status"], "ok")
            platform.assess()
            self.assertEqual(len(platform.store.read_all()), 1)

    def test_platform_empty_insufficient(self):
        with tempfile.TemporaryDirectory() as tmp:
            platform = ServiceCommPlatform(
                ServiceCommConfig(data_dir=tmp))
            self.assertEqual(platform.dashboard()["status"],
                             "insufficient data")


if __name__ == "__main__":
    unittest.main()
