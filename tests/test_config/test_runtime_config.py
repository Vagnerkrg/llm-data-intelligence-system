"""Tests for runtime configuration & secrets management (V1.32 #155).

Covers: loading from an explicit mapping, environment profiles and
their validation rules, fail-closed startup, secret redaction, the
feature flags, and the ``python -m src.config.runtime`` startup gate.
"""

import json
import logging
import os
import subprocess
import sys

import pytest

from src.api.auth import ApiKey
from src.api.rate_limit import RATE_LIMIT_ENV_VAR, check_rate_limit
from src.api.security_audit import (
    AUDIT_LOGGER_NAME,
    EVENT_AUTH_SUCCESS,
    log_security_event,
)
from src.config.runtime import (
    DEFAULT_RATE_LIMIT_PER_MINUTE,
    REDACTED,
    RuntimeConfig,
    config_report,
    ensure_runtime_config,
    load_runtime_config,
    redact_mapping,
    redact_value,
    validate_runtime_config,
)


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------


def test_load_defaults_from_empty_mapping():
    config = load_runtime_config(env={})
    assert config.environment == "development"
    assert config.debug is False
    assert config.llm_api_key is None
    assert config.llm_api_key_readonly is None
    assert config.groq_api_key is None
    assert config.rate_limit_per_minute == DEFAULT_RATE_LIMIT_PER_MINUTE
    assert config.is_feature_enabled("rate_limiting") is True
    assert config.is_feature_enabled("audit_logging") is True


def test_load_reads_known_values():
    config = load_runtime_config(
        env={
            "ENVIRONMENT": "Production",
            "DEBUG": "true",
            "LLM_API_KEY": "k1",
            "LLM_API_KEY_READONLY": "k2",
            "GROQ_API_KEY": "g1",
            "LLM_API_KEY_RATE_LIMIT_PER_MINUTE": "10",
            "LLM_FEATURE_FLAGS": "rate_limiting=false",
        }
    )
    assert config.environment == "production"
    assert config.debug is True
    assert config.llm_api_key == "k1"
    assert config.llm_api_key_readonly == "k2"
    assert config.groq_api_key == "g1"
    assert config.rate_limit_per_minute == 10
    assert config.is_feature_enabled("rate_limiting") is False
    assert config.is_feature_enabled("audit_logging") is True


def test_load_invalid_int_falls_back_to_default():
    config = load_runtime_config(env={"LLM_API_KEY_RATE_LIMIT_PER_MINUTE": "abc"})
    assert config.rate_limit_per_minute == DEFAULT_RATE_LIMIT_PER_MINUTE


def test_load_unknown_flag_name_is_ignored():
    config = load_runtime_config(env={"LLM_FEATURE_FLAGS": "not_a_flag=false"})
    assert config.is_feature_enabled("rate_limiting") is True
    assert config.is_feature_enabled("audit_logging") is True


def test_unknown_flag_defaults_to_enabled():
    config = load_runtime_config(env={})
    assert config.is_feature_enabled("some_future_flag") is True


# ---------------------------------------------------------------------------
# Validation rules
# ---------------------------------------------------------------------------


def test_development_without_keys_is_valid():
    assert validate_runtime_config(load_runtime_config(env={})) == []


def test_unknown_environment_is_a_violation():
    config = load_runtime_config(env={"ENVIRONMENT": "qa"})
    violations = validate_runtime_config(config)
    assert len(violations) == 1
    assert "qa" in violations[0]


def test_production_requires_llm_api_key():
    config = load_runtime_config(env={"ENVIRONMENT": "production"})
    violations = validate_runtime_config(config)
    assert any("LLM_API_KEY" in v for v in violations)


def test_production_placeholder_key_counts_as_missing():
    config = load_runtime_config(
        env={"ENVIRONMENT": "production", "LLM_API_KEY": "your_api_key_here"}
    )
    violations = validate_runtime_config(config)
    assert any("LLM_API_KEY" in v for v in violations)


def test_staging_requires_llm_api_key_but_not_groq():
    config = load_runtime_config(
        env={"ENVIRONMENT": "staging", "LLM_API_KEY": "real-key"}
    )
    assert validate_runtime_config(config) == []


def test_production_requires_groq_api_key():
    config = load_runtime_config(
        env={"ENVIRONMENT": "production", "LLM_API_KEY": "real-key"}
    )
    violations = validate_runtime_config(config)
    assert any("GROQ_API_KEY" in v for v in violations)


def test_debug_must_be_off_in_strict_environments():
    for environment in ("staging", "production"):
        config = load_runtime_config(
            env={
                "ENVIRONMENT": environment,
                "DEBUG": "true",
                "LLM_API_KEY": "real-key",
                "GROQ_API_KEY": "real-groq",
            }
        )
        violations = validate_runtime_config(config)
        assert any("debug" in v for v in violations), environment


def test_debug_allowed_in_development():
    config = load_runtime_config(env={"ENVIRONMENT": "development", "DEBUG": "true"})
    assert validate_runtime_config(config) == []


def test_readonly_key_must_differ_from_full_key():
    config = load_runtime_config(
        env={"LLM_API_KEY": "same", "LLM_API_KEY_READONLY": "same"}
    )
    violations = validate_runtime_config(config)
    assert any("LLM_API_KEY_READONLY" in v for v in violations)


def test_readonly_placeholder_does_not_trigger_scope_violation():
    config = load_runtime_config(
        env={"LLM_API_KEY": "real-key", "LLM_API_KEY_READONLY": "your_readonly_key_here"}
    )
    assert validate_runtime_config(config) == []


def test_non_positive_rate_limit_is_a_violation():
    config = RuntimeConfig(rate_limit_per_minute=0)
    violations = validate_runtime_config(config)
    assert any("LLM_API_KEY_RATE_LIMIT_PER_MINUTE" in v for v in violations)


def test_audit_logging_cannot_be_disabled_in_strict_environments():
    config = load_runtime_config(
        env={
            "ENVIRONMENT": "production",
            "LLM_API_KEY": "real-key",
            "GROQ_API_KEY": "real-groq",
            "LLM_FEATURE_FLAGS": "audit_logging=false",
        }
    )
    violations = validate_runtime_config(config)
    assert any("audit_logging" in v for v in violations)


def test_audit_logging_can_be_disabled_in_development():
    config = load_runtime_config(env={"LLM_FEATURE_FLAGS": "audit_logging=false"})
    assert validate_runtime_config(config) == []


def test_ensure_runtime_config_raises_listing_violations():
    config = load_runtime_config(env={"ENVIRONMENT": "production"})
    with pytest.raises(RuntimeError) as excinfo:
        ensure_runtime_config(config)
    assert "LLM_API_KEY" in str(excinfo.value)
    assert "GROQ_API_KEY" in str(excinfo.value)


def test_ensure_runtime_config_passes_when_valid():
    ensure_runtime_config(load_runtime_config(env={}))


# ---------------------------------------------------------------------------
# Redaction
# ---------------------------------------------------------------------------


def test_redact_value_masks_sensitive_keys():
    assert redact_value("LLM_API_KEY", "secret-value") == REDACTED
    assert redact_value("database_url", "postgres://x") == REDACTED
    assert redact_value("Authorization", "Bearer x") == REDACTED
    assert redact_value("app_name", "my-app") == "my-app"
    assert redact_value("LLM_API_KEY", None) is None


def test_redact_mapping_never_leaks_values():
    redacted = redact_mapping(
        {
            "LLM_API_KEY": "top-secret",
            "environment": "production",
            "rate_limit": 60,
        }
    )
    assert redacted["LLM_API_KEY"] == REDACTED
    assert redacted["environment"] == "production"
    assert redacted["rate_limit"] == 60
    assert "top-secret" not in json.dumps(redacted)


def test_config_report_reports_facts_not_values():
    config = load_runtime_config(
        env={
            "ENVIRONMENT": "production",
            "LLM_API_KEY": "top-secret",
            "GROQ_API_KEY": "groq-secret",
        }
    )
    report = config_report(config)
    assert report["llm_api_key_set"] is True
    assert report["groq_api_key_set"] is True
    assert "top-secret" not in json.dumps(report)
    assert "groq-secret" not in json.dumps(report)


# ---------------------------------------------------------------------------
# Feature flag wiring
# ---------------------------------------------------------------------------


def test_rate_limiting_flag_off_disables_limiter(monkeypatch):
    monkeypatch.setenv(RATE_LIMIT_ENV_VAR, "1")
    monkeypatch.setenv("LLM_FEATURE_FLAGS", "rate_limiting=false")
    api_key = ApiKey(scope="execute", key_id="flag-test")
    for _ in range(5):
        assert check_rate_limit(api_key) is api_key


def test_rate_limiting_flag_on_keeps_limiter(monkeypatch):
    monkeypatch.setenv(RATE_LIMIT_ENV_VAR, "1")
    monkeypatch.delenv("LLM_FEATURE_FLAGS", raising=False)
    api_key = ApiKey(scope="execute", key_id="flag-test-on")
    check_rate_limit(api_key)
    with pytest.raises(Exception) as excinfo:
        check_rate_limit(api_key)
    assert excinfo.value.status_code == 429


def test_audit_logging_flag_off_suppresses_events(monkeypatch, caplog):
    monkeypatch.setenv("LLM_FEATURE_FLAGS", "audit_logging=false")
    with caplog.at_level(logging.INFO, logger=AUDIT_LOGGER_NAME):
        log_security_event(event=EVENT_AUTH_SUCCESS, outcome="allowed")
    assert caplog.records == []


def test_audit_logging_flag_on_keeps_events(monkeypatch, caplog):
    monkeypatch.delenv("LLM_FEATURE_FLAGS", raising=False)
    with caplog.at_level(logging.INFO, logger=AUDIT_LOGGER_NAME):
        log_security_event(event=EVENT_AUTH_SUCCESS, outcome="allowed")
    assert len(caplog.records) == 1


# ---------------------------------------------------------------------------
# Startup gate CLI
# ---------------------------------------------------------------------------


def _run_gate(env_overrides, args):
    repo = os.path.join(os.path.dirname(__file__), "..", "..")
    env = dict(os.environ)
    for key in (
        "ENVIRONMENT",
        "DEBUG",
        "LLM_API_KEY",
        "LLM_API_KEY_READONLY",
        "GROQ_API_KEY",
        "LLM_API_KEY_RATE_LIMIT_PER_MINUTE",
        "LLM_FEATURE_FLAGS",
    ):
        env.pop(key, None)
    env.update(env_overrides)
    return subprocess.run(
        [sys.executable, "-m", "src.config.runtime", *args],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_gate_exits_zero_for_valid_dev_config():
    result = _run_gate({}, [])
    assert result.returncode == 0
    assert "violations: none" in result.stdout
    assert "llm_api_key_set: False" in result.stdout


def test_gate_exits_one_for_production_without_keys():
    result = _run_gate({"ENVIRONMENT": "production"}, [])
    assert result.returncode == 1
    assert "LLM_API_KEY" in result.stdout


def test_gate_strict_turns_dev_violation_into_failure():
    result = _run_gate(
        {"LLM_API_KEY_RATE_LIMIT_PER_MINUTE": "0"},
        ["--strict"],
    )
    assert result.returncode == 1
    assert "LLM_API_KEY_RATE_LIMIT_PER_MINUTE" in result.stdout


def test_gate_dev_violation_only_warns_without_strict():
    result = _run_gate({"LLM_API_KEY_RATE_LIMIT_PER_MINUTE": "0"}, [])
    assert result.returncode == 0
    assert "LLM_API_KEY_RATE_LIMIT_PER_MINUTE" in result.stdout
