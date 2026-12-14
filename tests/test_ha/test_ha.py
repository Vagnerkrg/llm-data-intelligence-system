"""Tests for the HA model (issue #132). Stdlib/unittest style so
they also run without the full repo environment."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.ha import alerts, degradation, failover, health, topology  # noqa: E402
from src.ha.config import HAConfig  # noqa: E402
from src.ha.platform import HAPlatform  # noqa: E402

REDUNDANT = {"name": "api", "replicas": [
    {"id": "api-1", "zone": "zone-a", "healthy": True},
    {"id": "api-2", "zone": "zone-b", "healthy": True},
]}
SINGLE = {"name": "api", "replicas": [
    {"id": "api-1", "zone": "zone-a", "healthy": True},
]}


class TestTopology(unittest.TestCase):
    def test_redundant_across_zones(self):
        result = topology.assess_service(REDUNDANT)
        self.assertEqual(result["status"], "redundant")
        self.assertTrue(result["survives_zone_loss"])

    def test_single_replica_at_risk(self):
        result = topology.assess_service(SINGLE)
        self.assertEqual(result["status"], "at risk")
        self.assertFalse(result["survives_zone_loss"])

    def test_no_replicas_insufficient_data(self):
        result = topology.assess_service({"name": "api", "replicas": []})
        self.assertEqual(result["status"], "insufficient data")

    def test_same_zone_at_risk(self):
        service = {"name": "api", "replicas": [
            {"id": "a", "zone": "zone-a", "healthy": True},
            {"id": "b", "zone": "zone-a", "healthy": True}]}
        self.assertEqual(topology.assess_service(service)["status"],
                         "at risk")

    def test_empty_topology_insufficient_data(self):
        self.assertEqual(topology.assess_topology([])["status"],
                         "insufficient data")


class TestHealth(unittest.TestCase):
    def test_quorum_majority(self):
        self.assertTrue(health.quorum(2, 3)["quorum"])
        self.assertFalse(health.quorum(1, 3)["quorum"])
        self.assertEqual(health.quorum(0, 0)["status"],
                         "insufficient data")

    def test_availability_measured_only(self):
        self.assertEqual(health.availability(None, None)["status"],
                         "insufficient data")
        result = health.availability(999, 1000, target=0.999)
        self.assertEqual(result["availability"], 0.999)
        self.assertTrue(result["meets_target"])

    def test_availability_invalid_samples(self):
        self.assertEqual(health.availability(10, 5)["status"],
                         "insufficient data")


class TestFailoverAndDegradation(unittest.TestCase):
    def test_plan_never_executes(self):
        plan = failover.failover_plan(REDUNDANT, failed_zone="zone-a")
        self.assertEqual(plan["status"], "plan ready")
        self.assertEqual(plan["survivors"], ["api-2"])
        self.assertFalse(plan["executes"])
        self.assertTrue(plan["requires_human_approval"])

    def test_plan_no_survivor(self):
        plan = failover.failover_plan(SINGLE, failed_zone="zone-a")
        self.assertEqual(plan["status"], "no survivor")

    def test_degradation_levels(self):
        self.assertEqual(degradation.degradation_level(2, 2)["level"],
                         "normal")
        self.assertEqual(degradation.degradation_level(1, 2)["level"],
                         "degraded")
        self.assertEqual(degradation.degradation_level(0, 2)["level"],
                         "down")
        self.assertEqual(degradation.degradation_level(0, 0)["status"],
                         "insufficient data")


class TestAlertsAndPlatform(unittest.TestCase):
    def test_alerts_insufficient_data(self):
        result = alerts.evaluate_alerts({})
        self.assertTrue(all(a["status"] == "insufficient data"
                            for a in result))

    def test_platform_dashboard_cost_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = HAConfig(data_dir=tmp, services=[REDUNDANT])
            platform = HAPlatform(config)
            dashboard = platform.dashboard()
            self.assertEqual(dashboard["ha_status"], "redundant")
            self.assertEqual(dashboard["monthly_cost"], 0.0)
            assessed = platform.assess(up_samples=100, total_samples=100)
            self.assertEqual(assessed["availability"]["availability"], 1.0)
            self.assertEqual(
                platform.failover_plan("missing")["status"],
                "insufficient data")


if __name__ == "__main__":
    unittest.main()
