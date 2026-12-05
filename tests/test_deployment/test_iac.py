"""Tests for infrastructure as code (V1.32 #153).

Covers: the multi-stage Dockerfile, the container entrypoint, the
Compose file, the Kubernetes manifests, the provider-neutral drift
detection, the `scripts/validate_iac.py` checker, and the GET /health
endpoint the containers and probes rely on.
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from src.api.app import app
from src.deployment.drift import (
    DeclaredState,
    ObservedState,
    declared_from_deployment_manifest,
    detect_drift,
    observed_from_environment,
)

REPO_ROOT = Path(__file__).resolve().parents[2]

client = TestClient(app)


# ---------------------------------------------------------------------------
# Dockerfile
# ---------------------------------------------------------------------------


def _dockerfile_text() -> str:
    return (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")


def test_dockerfile_is_multi_stage():
    stages = re.findall(r"^FROM\s+", _dockerfile_text(), flags=re.MULTILINE)
    assert len(stages) >= 2, "expected a multi-stage build (>= 2 FROM)"


def test_dockerfile_runs_as_non_root():
    users = re.findall(r"^USER\s+(\S+)", _dockerfile_text(), flags=re.MULTILINE)
    assert users, "Dockerfile must declare a USER"
    assert users[-1] not in ("root", "0"), "container must not run as root"


def test_dockerfile_has_healthcheck_on_health_endpoint():
    text = _dockerfile_text()
    assert re.search(r"^HEALTHCHECK\s+", text, flags=re.MULTILINE)
    assert "/health" in text


def test_entrypoint_validates_config_before_starting_server():
    entrypoint = (REPO_ROOT / "docker" / "entrypoint.sh").read_text(
        encoding="utf-8"
    )
    gate = entrypoint.index("python -m src.config.runtime --strict")
    server = entrypoint.index("uvicorn src.api.app:app")
    assert gate < server, "config gate must run before the server starts"


def test_dockerfile_has_no_literal_secret():
    for match in re.finditer(
        r"^ENV\s+(\S+)=(\S+)", _dockerfile_text(), flags=re.MULTILINE
    ):
        name, value = match.group(1), match.group(2).strip("\"'")
        if any(hint in name.upper() for hint in ("KEY", "SECRET", "TOKEN")):
            assert value in (
                "",
                "REPLACE_ME",
                "your_api_key_here",
                "change_me",
                "placeholder",
            ), f"literal secret in Dockerfile ENV {name}"


# ---------------------------------------------------------------------------
# docker-compose.yml
# ---------------------------------------------------------------------------


def _compose() -> dict:
    return yaml.safe_load(
        (REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    )


def test_compose_api_service_has_healthcheck_and_env_file():
    api = _compose()["services"]["api"]
    assert "healthcheck" in api
    assert "env_file" in api
    assert ".env" in api["env_file"]


def test_compose_api_has_no_literal_secret():
    api = _compose()["services"]["api"]
    environment = api.get("environment", {})
    items = (
        environment.items()
        if isinstance(environment, dict)
        else (line.split("=", 1) for line in environment)
    )
    for name, value in items:
        if any(hint in str(name).upper() for hint in ("KEY", "SECRET")):
            assert str(value).strip("\"'") in (
                "",
                "REPLACE_ME",
                "your_api_key_here",
                "change_me",
                "placeholder",
            ), f"literal secret in compose environment ({name})"


# ---------------------------------------------------------------------------
# Kubernetes manifests
# ---------------------------------------------------------------------------


def _k8s_manifest(name: str) -> dict:
    return yaml.safe_load(
        (REPO_ROOT / "k8s" / name).read_text(encoding="utf-8")
    )


def test_k8s_manifests_all_parse():
    expected = {
        "namespace.yaml",
        "configmap.yaml",
        "secret.yaml",
        "deployment.yaml",
        "service.yaml",
    }
    found = {path.name for path in (REPO_ROOT / "k8s").glob("*.yaml")}
    assert expected <= found


def test_k8s_deployment_has_probes_resources_and_non_root():
    deployment = _k8s_manifest("deployment.yaml")
    container = deployment["spec"]["template"]["spec"]["containers"][0]
    assert container["livenessProbe"]["httpGet"]["path"] == "/health"
    assert container["readinessProbe"]["httpGet"]["path"] == "/health"
    assert container["resources"]["requests"]
    assert container["resources"]["limits"]
    pod_security = deployment["spec"]["template"]["spec"]["securityContext"]
    assert pod_security["runAsNonRoot"] is True


def test_k8s_service_selector_matches_deployment_labels():
    deployment = _k8s_manifest("deployment.yaml")
    service = _k8s_manifest("service.yaml")
    labels = deployment["spec"]["template"]["metadata"]["labels"]
    selector = service["spec"]["selector"]
    assert all(labels.get(key) == value for key, value in selector.items())


def test_k8s_configmap_has_environment_and_secret_is_placeholders_only():
    configmap = _k8s_manifest("configmap.yaml")
    assert "ENVIRONMENT" in configmap["data"]
    secret = _k8s_manifest("secret.yaml")
    for name, value in secret["stringData"].items():
        assert str(value) in ("", "REPLACE_ME"), (
            f"k8s/secret.yaml holds a non-placeholder value for {name}"
        )


# ---------------------------------------------------------------------------
# Drift detection
# ---------------------------------------------------------------------------


def _declared() -> DeclaredState:
    return DeclaredState(
        image="llm-data-intelligence-system:abc123",
        environment="staging",
        replicas=1,
        cpu_request="500m",
        memory_request="1Gi",
        rate_limit_per_minute=60,
        feature_flags={"rate_limiting": True, "audit_logging": True},
    )


def _observed() -> ObservedState:
    return ObservedState(
        environment="staging",
        rate_limit_per_minute=60,
        feature_flags={"rate_limiting": True, "audit_logging": True},
    )


def test_drift_no_drift_when_states_match():
    assert not detect_drift(_declared(), _observed()).has_drift


def test_drift_image_mismatch_is_critical():
    observed = ObservedState(
        image="llm-data-intelligence-system:other",
        environment="staging",
    )
    report = detect_drift(_declared(), observed)
    assert report.has_drift
    assert report.critical_count == 1
    assert report.items[0].field == "image"


def test_drift_environment_mismatch_is_critical():
    report = detect_drift(
        _declared(), ObservedState(environment="production")
    )
    assert report.critical_count == 1
    assert report.items[0].field == "environment"


def test_drift_replicas_and_flags_are_warnings():
    report = detect_drift(
        _declared(),
        ObservedState(
            environment="staging",
            replicas=3,
            feature_flags={"rate_limiting": True, "audit_logging": False},
        ),
    )
    fields = {item.field for item in report.items}
    assert "replicas" in fields
    assert "feature_flag:audit_logging" in fields
    assert report.critical_count == 0


def test_drift_unknown_observed_fields_are_skipped():
    # The process cannot observe its own image or replicas: None means
    # "unknown", never "matching".
    report = detect_drift(_declared(), ObservedState())
    assert not report.has_drift


def test_drift_report_serializes_to_json():
    report = detect_drift(
        _declared(), ObservedState(environment="production")
    )
    parsed = json.loads(json.dumps(report.to_dict()))
    assert parsed["has_drift"] is True
    assert parsed["critical_count"] == 1


def test_declared_state_read_from_real_manifest():
    declared = declared_from_deployment_manifest(
        REPO_ROOT / "k8s" / "deployment.yaml"
    )
    assert declared.image == "llm-data-intelligence-system:latest"
    assert declared.replicas == 1
    assert declared.cpu_request == "500m"
    assert declared.memory_request == "1Gi"


def test_observed_state_read_from_environment_mapping():
    observed = observed_from_environment(
        {
            "ENVIRONMENT": "staging",
            "LLM_API_KEY_RATE_LIMIT_PER_MINUTE": "120",
            "LLM_FEATURE_FLAGS": "rate_limiting=true,audit_logging=false",
        }
    )
    assert observed.environment == "staging"
    assert observed.rate_limit_per_minute == 120
    assert observed.feature_flags == {
        "rate_limiting": True,
        "audit_logging": False,
    }


# ---------------------------------------------------------------------------
# scripts/validate_iac.py
# ---------------------------------------------------------------------------


def test_validate_iac_passes_on_this_repo():
    result = subprocess.run(
        [sys.executable, "scripts/validate_iac.py"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_validate_iac_fails_when_healthcheck_is_removed(tmp_path):
    copy = tmp_path / "repo"
    shutil.copytree(REPO_ROOT, copy, ignore=shutil.ignore_patterns(
        ".git", ".venv-v130", "__pycache__", ".pytest_cache", "tmp", "logs"
    ))
    dockerfile = copy / "Dockerfile"
    text = dockerfile.read_text(encoding="utf-8")
    text = re.sub(
        r"^HEALTHCHECK.*?(?=\n\n|\nENTRYPOINT)",
        "",
        text,
        flags=re.MULTILINE | re.DOTALL,
    )
    dockerfile.write_text(text, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "scripts/validate_iac.py", "--root", str(copy)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 1
    assert "HEALTHCHECK" in result.stdout


# ---------------------------------------------------------------------------
# GET /health (wired into the secured app in #153)
# ---------------------------------------------------------------------------


def test_health_endpoint_returns_healthy_without_api_key():
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "healthy"
    assert body["app"]
    assert body["version"]
