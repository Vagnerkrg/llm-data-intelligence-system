"""Tests for the cache/queue runtime configuration (V1.32 #158)."""

from __future__ import annotations

from src.config.runtime import (
    RuntimeConfig,
    config_report,
    load_runtime_config,
    validate_runtime_config,
)


def test_defaults_are_memory_backends() -> None:
    config = load_runtime_config({})
    assert config.cache_backend == "memory"
    assert config.queue_backend == "memory"
    assert config.redis_url == "redis://localhost:6379/0"
    assert config.cache_default_ttl_seconds == 300
    assert config.cache_max_entries == 1000
    assert config.worker_count == 1
    assert config.queue_max_depth == 1000
    assert config.job_max_retries == 3
    assert validate_runtime_config(config) == []


def test_env_overrides_are_parsed() -> None:
    config = load_runtime_config(
        {
            "LLM_CACHE_BACKEND": "redis",
            "LLM_QUEUE_BACKEND": "redis",
            "LLM_REDIS_URL": "redis://cache:6379/1",
            "LLM_CACHE_DEFAULT_TTL_SECONDS": "60",
            "LLM_CACHE_MAX_ENTRIES": "50",
            "LLM_WORKER_COUNT": "4",
            "LLM_QUEUE_MAX_DEPTH": "200",
            "LLM_JOB_MAX_RETRIES": "5",
        }
    )
    assert config.cache_backend == "redis"
    assert config.queue_backend == "redis"
    assert config.redis_url == "redis://cache:6379/1"
    assert config.cache_default_ttl_seconds == 60
    assert config.cache_max_entries == 50
    assert config.worker_count == 4
    assert config.queue_max_depth == 200
    assert config.job_max_retries == 5
    assert validate_runtime_config(config) == []


def test_invalid_cache_config_is_a_violation() -> None:
    config = load_runtime_config({"LLM_CACHE_BACKEND": "bogus"})
    violations = validate_runtime_config(config)
    assert any("cache backend" in v for v in violations)
    config = load_runtime_config({"LLM_WORKER_COUNT": "0"})
    violations = validate_runtime_config(config)
    assert any("LLM_WORKER_COUNT" in v for v in violations)
    config = load_runtime_config({"LLM_QUEUE_MAX_DEPTH": "0"})
    violations = validate_runtime_config(config)
    assert any("LLM_QUEUE_MAX_DEPTH" in v for v in violations)


def test_redis_url_password_never_leaks_into_report() -> None:
    config = load_runtime_config(
        {"LLM_REDIS_URL": "redis://:s3cret@localhost:6379/0"}
    )
    report = config_report(config)
    assert "s3cret" not in str(report)
    assert report["redis_url_set"] is True


def test_dataclass_defaults_match_loader() -> None:
    config = RuntimeConfig()
    assert config.cache_backend == "memory"
    assert config.queue_backend == "memory"
    assert validate_runtime_config(config) == []
