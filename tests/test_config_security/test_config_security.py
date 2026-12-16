"""Issue #95 tests. All secret-looking values are clearly fake."""
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.config_security.config import ConfigSecurityConfig  # noqa: E402
from src.config_security.core import (  # noqa: E402
    ChainProvider, ConfigError, ConfigField, EnvironmentProvider,
    MappingProvider, SecretValue, TypedConfigLoader, redact, redact_text,
    safe_exception_message, scan_for_leakage)
from src.config_security.platform import (  # noqa: E402
    CAPABILITIES, ConfigSecurityPlatform)
from src.config_security.store import JsonlStore  # noqa: E402

FAKE = "fake-test-value-0123456789"
SPECS = [
    ConfigField("environment", "ENVIRONMENT", "public", "str", True,
                allowed_values=("development", "staging", "production")),
    ConfigField("debug", "DEBUG", "public", "bool", default=False),
    ConfigField("internal_url", "INTERNAL_URL", "private"),
    ConfigField("api_key", "LLM_API_KEY", "secret", required=True),
]


def loader(values):
    return TypedConfigLoader(MappingProvider(values))


class CoreTest(unittest.TestCase):
    def test_typed_load_and_masked_view(self):
        loaded = loader({"ENVIRONMENT": "staging", "DEBUG": "false",
                         "INTERNAL_URL": "http://internal.invalid",
                         "LLM_API_KEY": FAKE}).load(SPECS)
        self.assertIs(loaded.values["debug"], False)
        self.assertEqual(loaded.secrets["api_key"].reveal(), FAKE)
        self.assertEqual(loaded.public_view()["api_key"], "***")
        self.assertNotIn(FAKE, repr(loaded.public_view()))

    def test_secret_value_never_renders(self):
        secret = SecretValue(FAKE)
        for rendered in (repr(secret), str(secret), f"{secret}", f"{secret:>30}"):
            self.assertNotIn(FAKE, rendered)
        self.assertEqual(secret, SecretValue(FAKE))

    def test_missing_required_fail_fast_names_only(self):
        with self.assertRaises(ConfigError) as ctx:
            loader({"ENVIRONMENT": "staging"}).load(SPECS)
        self.assertIn("api_key", str(ctx.exception))
        self.assertNotIn(FAKE, str(ctx.exception))

    def test_placeholder_and_short_secret_rejected(self):
        for bad in ("changeme", "short"):
            with self.assertRaises(ConfigError):
                loader({"ENVIRONMENT": "staging",
                        "LLM_API_KEY": bad}).load(SPECS)

    def test_secret_default_forbidden(self):
        with self.assertRaises(ConfigError):
            ConfigField("k", "K", "secret", default="x")

    def test_invalid_bool_and_allowed_value(self):
        with self.assertRaises(ConfigError):
            loader({"ENVIRONMENT": "moon", "LLM_API_KEY": FAKE}).load(SPECS)
        with self.assertRaises(ConfigError):
            loader({"ENVIRONMENT": "staging", "DEBUG": "maybe",
                    "LLM_API_KEY": FAKE}).load(SPECS)

    def test_chain_and_environment_providers(self):
        chain = ChainProvider([MappingProvider({}),
                               EnvironmentProvider({"A": "1"})])
        self.assertEqual(chain.get("A"), "1")
        self.assertIsNone(chain.get("MISSING"))

    def test_redact_mapping_text_and_exception(self):
        payload = {"api_key": FAKE, "nested": {"password": FAKE, "ok": 1},
                   "note": f"key is {FAKE}"}
        redacted = redact(payload, known_secrets=[FAKE])
        self.assertNotIn(FAKE, repr(redacted))
        self.assertEqual(redacted["nested"]["ok"], 1)
        self.assertNotIn(FAKE, redact_text(f"Bearer {FAKE}"))
        self.assertNotIn(FAKE, safe_exception_message(
            RuntimeError(f"failed with {FAKE}"), [FAKE]))

    def test_scan_findings_carry_no_value(self):
        text = f'api_key = "{FAKE}"\nplain line\n'
        findings = scan_for_leakage(text)
        self.assertTrue(findings)
        self.assertNotIn(FAKE, repr(findings))
        self.assertEqual(findings[0]["line"], 1)

    def test_scan_clean_text(self):
        self.assertEqual(scan_for_leakage("ENVIRONMENT=staging\n"), [])


class PlatformTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        store = JsonlStore(os.path.join(self.tmp.name, "store.jsonl"))
        self.platform = ConfigSecurityPlatform(
            ConfigSecurityConfig(store_path=store.path), store)

    def tearDown(self):
        self.tmp.cleanup()

    def declaration(self, **overrides):
        payload = {
            "declared_by": "alice", "approved_by": "bob",
            "declared_at": datetime.now(timezone.utc).isoformat(),
            "provider": "environment",
            "capabilities": list(CAPABILITIES),
            "items": [
                {"name": "environment", "env_name": "ENVIRONMENT",
                 "category": "public"},
                {"name": "internal_url", "env_name": "INTERNAL_URL",
                 "category": "private"},
                {"name": "api_key", "env_name": "LLM_API_KEY",
                 "category": "secret"},
            ],
        }
        payload.update(overrides)
        return payload

    def test_empty_is_insufficient_data(self):
        gate = self.platform.gate()
        self.assertEqual(gate["status"], "insufficient data")
        self.assertFalse(gate["ready"])

    def test_ready_declaration(self):
        self.platform.declare(self.declaration())
        self.assertTrue(self.platform.gate()["ready"])

    def test_same_approver_blocked(self):
        self.platform.declare(self.declaration(approved_by="alice"))
        self.assertFalse(self.platform.gate()["ready"])

    def test_missing_capability_blocked(self):
        self.platform.declare(self.declaration(capabilities=[]))
        self.assertFalse(self.platform.gate()["ready"])

    def test_secret_value_field_rejected(self):
        with self.assertRaises(ValueError):
            self.platform.declare(self.declaration(
                items=[{"name": "k", "env_name": "K", "category": "secret",
                        "secret_value": FAKE}]))

    def test_stale_declaration_blocked(self):
        self.platform.declare(self.declaration(
            declared_at="2020-01-01T00:00:00+00:00"))
        self.assertFalse(self.platform.gate()["ready"])


if __name__ == "__main__":
    unittest.main()
