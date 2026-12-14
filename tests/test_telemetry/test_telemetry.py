"""Telemetry policy tests (issue #135), unittest, stdlib only."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.telemetry.cardinality import assess_cardinality, estimate_series
from src.telemetry.config import TelemetryConfig
from src.telemetry.correlation import assess_correlation
from src.telemetry.pipeline import validate_pipeline
from src.telemetry.platform import TelemetryPlatform
from src.telemetry.retention import assess_retention
from src.telemetry.sampling import assess_sampling
from src.telemetry.signals import validate_catalog, validate_signal

METRIC = {"name": "http_requests_total", "kind": "metric",
          "metric_type": "counter", "unit": "1", "owner": "api",
          "purpose": "traffic", "labels": {"method": 7,
                                           "status_class": 5},
          "retention_days": 90}
LOG = {"name": "app_log", "kind": "log", "level": "info",
       "structured": True, "owner": "api", "purpose": "diagnosis",
       "fields": ["timestamp", "level", "message", "trace_id"],
       "retention_days": 30}
TRACE = {"name": "ask_request", "kind": "trace", "owner": "api",
         "purpose": "flow", "sampling_rate": 0.1, "keep_errors": True,
         "retention_days": 14}
PIPELINE = {"stages": ["collect", "redact", "sample", "export",
                       "store"], "exporter": "otlp",
            "backpressure": "drop_oldest", "queue_capacity": 10000,
            "propagation": "w3c_traceparent"}


class TestSignals(unittest.TestCase):
    def test_valid_catalog_ok(self):
        result = validate_catalog([METRIC, LOG, TRACE])
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["by_kind"],
                         {"log": 1, "metric": 1, "trace": 1})

    def test_empty_catalog_insufficient(self):
        self.assertEqual(validate_catalog([])["status"],
                         "insufficient data")

    def test_forbidden_log_field(self):
        bad = dict(LOG, fields=["message", "password", "trace_id"])
        self.assertTrue(any("forbidden" in i
                            for i in validate_signal(bad)))

    def test_log_needs_correlation_and_structure(self):
        bad = dict(LOG, structured=False, fields=["message"])
        issues = validate_signal(bad)
        self.assertTrue(any("structured" in i for i in issues))
        self.assertTrue(any("correlation" in i for i in issues))

    def test_high_cardinality_label_rejected(self):
        bad = dict(METRIC, labels={"user_id": 1000})
        self.assertTrue(any("high-cardinality" in i
                            for i in validate_signal(bad)))

    def test_duplicate_names(self):
        result = validate_catalog([METRIC, METRIC])
        self.assertEqual(result["status"], "violations")


class TestCardinality(unittest.TestCase):
    def test_estimate_product(self):
        self.assertEqual(estimate_series(METRIC), 35)

    def test_unknown_label_cardinality(self):
        bad = dict(METRIC, labels={"method": None})
        self.assertIsNone(estimate_series(bad))
        result = assess_cardinality([bad], 100, 1000)
        self.assertEqual(result["status"], "insufficient data")

    def test_over_budget(self):
        result = assess_cardinality([METRIC], 10, None)
        self.assertEqual(result["status"], "over budget")

    def test_no_budget_declared(self):
        result = assess_cardinality([METRIC], None, None)
        self.assertEqual(result["status"], "insufficient data")


class TestPipeline(unittest.TestCase):
    def test_valid_pipeline(self):
        self.assertEqual(validate_pipeline(PIPELINE)["status"], "ok")

    def test_redact_after_export_rejected(self):
        bad = dict(PIPELINE, stages=["collect", "export", "redact"])
        self.assertTrue(any("before export" in i
                            for i in validate_pipeline(bad)["issues"]))

    def test_unbounded_queue_rejected(self):
        bad = {k: v for k, v in PIPELINE.items()
               if k != "queue_capacity"}
        self.assertTrue(any("queue_capacity" in i
                            for i in validate_pipeline(bad)["issues"]))

    def test_inline_credentials_rejected(self):
        bad = dict(PIPELINE, endpoint_credentials="x")
        self.assertEqual(validate_pipeline(bad)["status"], "violations")


class TestSamplingRetentionCorrelation(unittest.TestCase):
    def test_sampling_ok(self):
        self.assertEqual(assess_sampling([TRACE])["status"], "ok")

    def test_sampled_without_keep_errors(self):
        bad = dict(TRACE, keep_errors=False)
        self.assertEqual(assess_sampling([bad])["status"], "violations")

    def test_retention_ceiling_needs_justification(self):
        bad = dict(TRACE, retention_days=365)
        self.assertEqual(assess_retention([bad])["status"],
                         "violations")
        ok = dict(bad, retention_justification="audit")
        self.assertEqual(assess_retention([ok])["status"], "ok")

    def test_correlation_ok_and_label_rule(self):
        self.assertEqual(
            assess_correlation([LOG, TRACE], PIPELINE)["status"], "ok")
        bad = dict(METRIC, labels={"trace_id": 5})
        self.assertEqual(
            assess_correlation([bad], PIPELINE)["status"], "violations")


class TestPlatform(unittest.TestCase):
    def test_empty_is_insufficient_not_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            platform = TelemetryPlatform(
                TelemetryConfig(data_dir=tmp))
            self.assertEqual(platform.assess()["verdict"],
                             "insufficient data")

    def test_full_declared_policy_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            platform = TelemetryPlatform(TelemetryConfig(
                data_dir=tmp, signals=[METRIC, LOG, TRACE],
                pipeline=PIPELINE, max_cardinality_per_metric=100,
                max_total_series=1000))
            result = platform.assess()
            self.assertEqual(result["verdict"], "ok")
            self.assertEqual(result["cost_monthly"], 0.0)


if __name__ == "__main__":
    unittest.main()
