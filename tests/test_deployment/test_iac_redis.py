"""Tests for the Redis IaC manifests (V1.32 #158)."""

from __future__ import annotations

import pathlib

import yaml

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]


def _compose():
    with open(REPO_ROOT / "docker-compose.yml") as handle:
        return yaml.safe_load(handle)


def _k8s(name: str):
    with open(REPO_ROOT / "k8s" / name) as handle:
        return yaml.safe_load(handle)


def test_compose_redis_service_is_local_only() -> None:
    compose = _compose()
    redis = compose["services"]["redis"]
    assert redis["image"].startswith("redis:")
    assert redis["ports"] == ["127.0.0.1:6379:6379"]
    assert "redis-data" in compose["volumes"]
    assert "--appendonly" in redis["command"]
    assert redis["healthcheck"]["test"] == ["CMD", "redis-cli", "ping"]


def test_compose_api_depends_on_redis() -> None:
    compose = _compose()
    api = compose["services"]["api"]
    assert "redis" in api["depends_on"]
    environment = api["environment"]
    assert "LLM_CACHE_BACKEND=${LLM_CACHE_BACKEND:-memory}" in environment
    assert "LLM_QUEUE_BACKEND=${LLM_QUEUE_BACKEND:-memory}" in environment
    assert (
        "LLM_REDIS_URL=${LLM_REDIS_URL:-redis://redis:6379/0}"
        in environment
    )


def test_k8s_redis_deployment_is_clusterip_only() -> None:
    deployment = _k8s("redis-deployment.yaml")
    container = deployment["spec"]["template"]["spec"]["containers"][0]
    assert container["image"].startswith("redis:")
    assert container["ports"][0]["containerPort"] == 6379
    assert container["livenessProbe"]["exec"]["command"] == [
        "redis-cli",
        "ping",
    ]
    assert container["readinessProbe"]["exec"]["command"] == [
        "redis-cli",
        "ping",
    ]
    security = deployment["spec"]["template"]["spec"]["securityContext"]
    assert security["runAsNonRoot"] is True
    assert security["runAsUser"] == 999
    service = _k8s("redis-service.yaml")
    assert service["spec"]["type"] == "ClusterIP"
    assert service["spec"]["ports"][0]["port"] == 6379
    pvc = _k8s("redis-pvc.yaml")
    assert pvc["spec"]["resources"]["requests"]["storage"] == "1Gi"


def test_k8s_configmap_carries_cache_queue_vars() -> None:
    configmap = _k8s("configmap.yaml")
    data = configmap["data"]
    assert data["LLM_CACHE_BACKEND"] == "memory"
    assert data["LLM_QUEUE_BACKEND"] == "memory"
    assert (
        data["LLM_REDIS_URL"]
        == "redis://llm-data-intelligence-redis:6379/0"
    )


def test_env_example_documents_cache_queue() -> None:
    text = (REPO_ROOT / ".env.example").read_text()
    for var in (
        "LLM_CACHE_BACKEND",
        "LLM_QUEUE_BACKEND",
        "LLM_REDIS_URL",
        "LLM_WORKER_COUNT",
        "LLM_QUEUE_MAX_DEPTH",
    ):
        assert var in text
