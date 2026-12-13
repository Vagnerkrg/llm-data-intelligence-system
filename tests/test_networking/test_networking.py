"""Tests for the networking layer (V1.32 #156), declared inputs only."""
import time

from src.networking.config import NetworkingConfig
from src.networking.platform import NetworkingPlatform
from src.networking.reports import build_report


def _platform(tmp_path, **kw):
    return NetworkingPlatform(NetworkingConfig(
        data_dir=str(tmp_path), **kw))


def test_default_topology_is_valid(tmp_path):
    dash = _platform(tmp_path).dashboard()
    assert dash["network_health"] == "ok"
    assert "database" in dash["segments"]["private-data"]
    assert dash["monthly_cost"] == 0.0


def test_public_service_is_a_violation(tmp_path):
    p = _platform(tmp_path, services={"api": "edge"})
    assert p.dashboard()["network_health"] == "violations"


def test_egress_deny_by_default(tmp_path):
    p = _platform(tmp_path, egress_allowlist=("example.com",))
    assert p.egress("api.example.com")["allowed"] is True
    assert p.egress("evil.test")["allowed"] is False


def test_policy_deny_by_default_and_audit(tmp_path):
    p = _platform(tmp_path)
    flow = {"source": "app", "destination": "private-data", "port": 5432}
    assert p.evaluate_flow([], flow)["action"] == "deny"
    rules = [{"name": "app-to-db", "action": "allow", "source": "app",
              "destination": "private-data", "port": 5432}]
    result = p.evaluate_flow(rules, flow)
    assert result["action"] == "allow"
    assert result["audit"]["port"] == 5432
    assert p.metrics()["denied_flows"] == 1


def test_load_balancer_skips_unhealthy(tmp_path):
    p = _platform(tmp_path)
    backends = [{"name": "api-1", "healthy": False, "connections": 0},
                {"name": "api-2", "healthy": True, "connections": 5},
                {"name": "api-3", "healthy": True, "connections": 2}]
    assert p.select_backend(backends)["selected"] == "api-3"


def test_load_balancer_insufficient_data(tmp_path):
    p = _platform(tmp_path)
    assert p.select_backend([])["status"] == "insufficient data"
    down = [{"name": "api-1", "healthy": False}]
    assert p.select_backend(down)["status"] == "no healthy backend"


def test_tls_states(tmp_path):
    p = _platform(tmp_path)
    now = time.time()
    certs = [{"name": "a", "expires_at": now + 90 * 86400},
             {"name": "b", "expires_at": now + 5 * 86400},
             {"name": "c"}]
    result = p.certificates(certs)
    states = {c["name"]: c["state"] for c in result["certificates"]}
    assert states == {"a": "valid", "b": "expiring", "c": "unknown"}
    assert p.certificates([])["status"] == "insufficient data"


def test_capacity_insufficient_data(tmp_path):
    cap = _platform(tmp_path).capacity(connections=10)
    assert cap["status"] == "insufficient data"
    assert cap["connection_utilisation"] is None


def test_capacity_utilisation(tmp_path):
    p = _platform(tmp_path, connection_capacity=100)
    assert p.capacity(connections=40)["connection_utilisation"] == 0.4


def test_alerts_declared_only(tmp_path):
    p = _platform(tmp_path)
    result = p.alerts({"blocked_per_minute": 50},
                      {"blocked_per_minute": 10})
    assert result["status"] == "alert"
    assert "dns_failures" in result["insufficient_data"]


def test_reports(tmp_path):
    p = _platform(tmp_path)
    assert build_report(p, "health")["dashboard"]["monthly_cost"] == 0.0
    assert build_report(p, "tls")["status"] == "insufficient data"
    assert build_report(p, "nope")["status"] == "failed"


def test_config_from_env(monkeypatch):
    monkeypatch.setenv("LLM_NET_EGRESS_ALLOWLIST", "Example.com, api.test")
    monkeypatch.setenv("LLM_NET_CONNECTION_CAPACITY", "250")
    cfg = NetworkingConfig.from_env()
    assert cfg.egress_allowlist == ("example.com", "api.test")
    assert cfg.connection_capacity == 250.0
