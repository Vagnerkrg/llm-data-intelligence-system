"""Tests for load-test scenarios and config (V1.32 #151)."""

from __future__ import annotations

import pytest

from src.performance.config import (
    ensure_performance_config,
    load_performance_config,
    validate_performance_config,
)
from src.performance.scenarios import SCENARIO_KINDS, Scenario, preset, preset_names


def test_presets_cover_all_kinds() -> None:
    names = preset_names()
    assert set(names) == {"normal", "peak", "stress", "spike", "endurance", "gate"}
    for name in names:
        scenario = preset(name)
        assert scenario.kind in SCENARIO_KINDS
        assert scenario.virtual_users >= 1
        assert scenario.duration_seconds >= 1


def test_preset_unknown_raises() -> None:
    with pytest.raises(KeyError):
        preset("nope")


def test_scenario_round_trip() -> None:
    scenario = Scenario(
        name="custom",
        kind="stress",
        virtual_users=10,
        duration_seconds=20,
        ramp_up_seconds=2,
        target_rps=5.0,
        max_iterations=100,
    )
    rebuilt = Scenario.from_dict(scenario.to_dict())
    assert rebuilt == scenario


def test_scenario_validation_caps() -> None:
    scenario = Scenario(
        name="too-big", kind="load", virtual_users=500, duration_seconds=900
    )
    violations = scenario.validate(max_virtual_users=200, max_duration_seconds=600)
    assert any("virtual_users" in item for item in violations)
    assert any("duration_seconds" in item for item in violations)


def test_scenario_validation_unknown_kind() -> None:
    scenario = Scenario(name="x", kind="mystery", virtual_users=1, duration_seconds=1)
    assert scenario.validate(max_virtual_users=200, max_duration_seconds=600)


def test_scenario_validation_ramp_up_beyond_duration() -> None:
    scenario = Scenario(
        name="x",
        kind="load",
        virtual_users=1,
        duration_seconds=5,
        ramp_up_seconds=10,
    )
    violations = scenario.validate(max_virtual_users=200, max_duration_seconds=600)
    assert any("ramp_up_seconds" in item for item in violations)


def test_config_defaults() -> None:
    config = load_performance_config({})
    assert config.p95_latency_ms == 2000.0
    assert config.p99_latency_ms == 5000.0
    assert config.max_error_rate == 0.01
    assert config.max_virtual_users == 200
    assert config.retention_days == 90
    assert validate_performance_config(config) == []


def test_config_env_overrides() -> None:
    config = load_performance_config(
        {
            "LLM_PERF_P95_LATENCY_MS": "500",
            "LLM_PERF_MAX_ERROR_RATE": "0.05",
            "LLM_PERF_DATA_DIR": "elsewhere",
        }
    )
    assert config.p95_latency_ms == 500.0
    assert config.max_error_rate == 0.05
    assert config.data_dir == "elsewhere"


def test_config_invalid_values_fall_back() -> None:
    config = load_performance_config({"LLM_PERF_P95_LATENCY_MS": "not-a-number"})
    assert config.p95_latency_ms == 2000.0


def test_config_validation_errors() -> None:
    config = load_performance_config(
        {
            "LLM_PERF_P95_LATENCY_MS": "5000",
            "LLM_PERF_P99_LATENCY_MS": "1000",
            "LLM_PERF_MAX_ERROR_RATE": "2",
        }
    )
    violations = validate_performance_config(config)
    assert any("P99" in item for item in violations)
    assert any("MAX_ERROR_RATE" in item for item in violations)
    with pytest.raises(ValueError):
        ensure_performance_config(config)
