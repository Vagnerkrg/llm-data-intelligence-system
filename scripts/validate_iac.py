#!/usr/bin/env python3
"""Validate the provider-neutral IaC artifacts in this repository.

V1.32 (#153) — used locally and by the CI/CD pipeline (#154).

Checks, all without a cloud provider and without Docker:

- Dockerfile: multi-stage build, non-root USER, HEALTHCHECK present,
  entrypoint that runs the fail-closed config gate, and no literal
  secret value in any ENV line.
- docker-compose.yml: parses, the api service has a healthcheck and
  reads secrets from env_file (never from inline environment values);
  the redis service (V1.32 #158) has a healthcheck, binds to
  localhost only and has a data volume.
- k8s/*.yaml: every manifest parses; the Deployment has liveness and
  readiness probes, resource requests/limits and a non-root security
  context; the Service selector matches the Deployment labels; the
  Secret holds placeholders only (no real secret is committed); the
  Redis Deployment/Service/PVC (V1.32 #158) follow the same rules
  with redis-cli ping probes and a ClusterIP service.

Usage:
    python scripts/validate_iac.py [--root PATH]

Exit code 0 when every check passes, 1 otherwise. The output is a
one-line-per-check report so CI logs stay readable.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import yaml

# Values that mean "no real secret was configured" (same contract as
# src/config/runtime.py PLACEHOLDER_VALUES, plus the K8s template one).
PLACEHOLDER_VALUES = {
    "",
    "REPLACE_ME",
    "your_api_key_here",
    "your_key_here",
    "your_readonly_key_here",
    "your_groq_api_key_here",
    "change_me",
    "changeme",
    "placeholder",
}

SECRET_NAME_HINTS = ("KEY", "SECRET", "TOKEN", "PASSWORD")


def _is_secret_name(name: str) -> bool:
    upper = name.upper()
    return any(hint in upper for hint in SECRET_NAME_HINTS)


def _check_dockerfile(root: Path, failures: list[str], passes: list[str]) -> None:
    path = root / "Dockerfile"
    if not path.exists():
        failures.append("Dockerfile: missing")
        return
    text = path.read_text(encoding="utf-8")

    stages = re.findall(r"^FROM\s+", text, flags=re.MULTILINE)
    if len(stages) >= 2:
        passes.append(f"Dockerfile: multi-stage build ({len(stages)} stages)")
    else:
        failures.append("Dockerfile: expected a multi-stage build (>= 2 FROM)")

    user_lines = re.findall(r"^USER\s+(\S+)", text, flags=re.MULTILINE)
    if user_lines and user_lines[-1] not in ("root", "0"):
        passes.append(f"Dockerfile: non-root USER ({user_lines[-1]})")
    else:
        failures.append("Dockerfile: expected a non-root USER (e.g. appuser)")

    if re.search(r"^HEALTHCHECK\s+", text, flags=re.MULTILINE):
        passes.append("Dockerfile: HEALTHCHECK present")
    else:
        failures.append("Dockerfile: HEALTHCHECK missing")

    if "src.config.runtime --strict" in text or "entrypoint.sh" in text:
        passes.append("Dockerfile: startup gate (runtime config validation)")
    else:
        failures.append(
            "Dockerfile: expected the fail-closed config gate "
            "(python -m src.config.runtime --strict)"
        )

    entrypoint = root / "docker" / "entrypoint.sh"
    if entrypoint.exists() and "src.api.app:app" in entrypoint.read_text(
        encoding="utf-8"
    ):
        passes.append("docker/entrypoint.sh: serves the secured app (src.api.app)")
    else:
        failures.append(
            "docker/entrypoint.sh: expected uvicorn src.api.app:app "
            "(the secured app, not the legacy src/main.py app)"
        )

    for match in re.finditer(r"^ENV\s+(\S+)=(\S+)", text, flags=re.MULTILINE):
        name, value = match.group(1), match.group(2).strip("\"'")
        if _is_secret_name(name) and value not in PLACEHOLDER_VALUES:
            failures.append(f"Dockerfile: literal secret in ENV {name}")
    if not any(
        "literal secret" in failure for failure in failures
    ):
        passes.append("Dockerfile: no literal secret in ENV lines")


def _check_compose(root: Path, failures: list[str], passes: list[str]) -> None:
    path = root / "docker-compose.yml"
    if not path.exists():
        failures.append("docker-compose.yml: missing")
        return
    try:
        compose = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        failures.append(f"docker-compose.yml: invalid YAML ({exc})")
        return

    services = compose.get("services", {})
    api = services.get("api")
    if api is None:
        failures.append("docker-compose.yml: no 'api' service")
        return
    passes.append("docker-compose.yml: parses, 'api' service present")

    if "healthcheck" in api:
        passes.append("docker-compose.yml: api has a healthcheck")
    else:
        failures.append("docker-compose.yml: api has no healthcheck")

    if "env_file" in api:
        passes.append("docker-compose.yml: api reads secrets from env_file")
    else:
        failures.append("docker-compose.yml: api must read secrets from env_file")

    environment = api.get("environment", {})
    if isinstance(environment, dict):
        items = environment.items()
    else:
        items = (line.split("=", 1) for line in environment)
    for name, value in items:
        value = str(value).strip("\"'")
        if _is_secret_name(str(name)) and value not in PLACEHOLDER_VALUES:
            failures.append(
                f"docker-compose.yml: literal secret in api environment ({name})"
            )
    if not any("literal secret" in f for f in failures):
        passes.append("docker-compose.yml: no literal secret in environment")

    # V1.32 (#158) — the redis service backs the cache/queue backends.
    redis = services.get("redis")
    if redis is None:
        failures.append("docker-compose.yml: no 'redis' service (#158)")
        return
    passes.append("docker-compose.yml: 'redis' service present")

    if "healthcheck" in redis:
        passes.append("docker-compose.yml: redis has a healthcheck")
    else:
        failures.append("docker-compose.yml: redis has no healthcheck")

    # Localhost-only binding: the local Redis must never be exposed
    # beyond the machine it runs on.
    ports = redis.get("ports", [])
    if ports and all(
        str(port).startswith("127.0.0.1:") for port in ports
    ):
        passes.append("docker-compose.yml: redis binds to localhost only")
    else:
        failures.append(
            "docker-compose.yml: redis must bind to 127.0.0.1 only "
            f"(got ports={ports!r})"
        )

    if redis.get("volumes"):
        passes.append("docker-compose.yml: redis has a data volume")
    else:
        failures.append("docker-compose.yml: redis has no data volume")


def _check_k8s(root: Path, failures: list[str], passes: list[str]) -> None:
    k8s_dir = root / "k8s"
    if not k8s_dir.is_dir():
        failures.append("k8s/: directory missing")
        return

    manifests: dict[str, dict] = {}
    for path in sorted(k8s_dir.glob("*.yaml")):
        try:
            manifests[path.name] = yaml.safe_load(
                path.read_text(encoding="utf-8")
            )
        except yaml.YAMLError as exc:
            failures.append(f"k8s/{path.name}: invalid YAML ({exc})")
    if failures:
        return
    passes.append(f"k8s/: {len(manifests)} manifests parse")

    deployment = manifests.get("deployment.yaml", {})
    template = deployment.get("spec", {}).get("template", {})
    pod_spec = template.get("spec", {})
    containers = pod_spec.get("containers", [])
    if not containers:
        failures.append("k8s/deployment.yaml: no containers")
        return
    container = containers[0]

    for probe in ("livenessProbe", "readinessProbe"):
        if probe in container and container[probe].get("httpGet", {}).get(
            "path"
        ) == "/health":
            passes.append(f"k8s/deployment.yaml: {probe} on /health")
        else:
            failures.append(
                f"k8s/deployment.yaml: {probe} on /health missing"
            )

    resources = container.get("resources", {})
    if resources.get("requests") and resources.get("limits"):
        passes.append("k8s/deployment.yaml: resource requests and limits set")
    else:
        failures.append(
            "k8s/deployment.yaml: resource requests/limits missing"
        )

    security = pod_spec.get("securityContext", {})
    if security.get("runAsNonRoot") is True:
        passes.append("k8s/deployment.yaml: runAsNonRoot")
    else:
        failures.append("k8s/deployment.yaml: runAsNonRoot missing")

    if container.get("image", "").endswith(":latest"):
        passes.append(
            "k8s/deployment.yaml: image tag is a placeholder (:latest) — "
            "CI must replace it with the commit SHA (issue #154)"
        )

    service = manifests.get("service.yaml", {})
    selector = service.get("spec", {}).get("selector", {})
    labels = template.get("metadata", {}).get("labels", {})
    if selector and all(labels.get(k) == v for k, v in selector.items()):
        passes.append("k8s/service.yaml: selector matches Deployment labels")
    else:
        failures.append(
            "k8s/service.yaml: selector does not match Deployment labels"
        )

    configmap = manifests.get("configmap.yaml", {})
    if "ENVIRONMENT" in configmap.get("data", {}):
        passes.append("k8s/configmap.yaml: ENVIRONMENT present")
    else:
        failures.append("k8s/configmap.yaml: ENVIRONMENT missing")

    secret = manifests.get("secret.yaml", {})
    for name, value in secret.get("stringData", {}).items():
        if str(value).strip("\"'") not in PLACEHOLDER_VALUES:
            failures.append(
                f"k8s/secret.yaml: non-placeholder value for {name} — "
                "real secrets must never be committed"
            )
    if not any("non-placeholder" in f for f in failures):
        passes.append("k8s/secret.yaml: placeholders only")

    # V1.32 (#158) — Redis Deployment/Service/PVC for cache/queue.
    redis_deployment = manifests.get("redis-deployment.yaml", {})
    redis_template = redis_deployment.get("spec", {}).get("template", {})
    redis_pod_spec = redis_template.get("spec", {})
    redis_containers = redis_pod_spec.get("containers", [])
    if not redis_containers:
        failures.append("k8s/redis-deployment.yaml: no containers")
        return
    redis_container = redis_containers[0]
    for probe in ("livenessProbe", "readinessProbe"):
        command = redis_container.get(probe, {}).get("exec", {}).get("command", [])
        if command == ["redis-cli", "ping"]:
            passes.append(
                f"k8s/redis-deployment.yaml: {probe} runs redis-cli ping"
            )
        else:
            failures.append(
                f"k8s/redis-deployment.yaml: {probe} must run redis-cli ping"
            )
    redis_resources = redis_container.get("resources", {})
    if redis_resources.get("requests") and redis_resources.get("limits"):
        passes.append(
            "k8s/redis-deployment.yaml: resource requests and limits set"
        )
    else:
        failures.append(
            "k8s/redis-deployment.yaml: resource requests/limits missing"
        )
    if redis_pod_spec.get("securityContext", {}).get("runAsNonRoot") is True:
        passes.append("k8s/redis-deployment.yaml: runAsNonRoot")
    else:
        failures.append("k8s/redis-deployment.yaml: runAsNonRoot missing")

    redis_service = manifests.get("redis-service.yaml", {})
    redis_selector = redis_service.get("spec", {}).get("selector", {})
    redis_labels = redis_template.get("metadata", {}).get("labels", {})
    if redis_service.get("spec", {}).get("type") == "ClusterIP":
        passes.append("k8s/redis-service.yaml: ClusterIP (internal only)")
    else:
        failures.append(
            "k8s/redis-service.yaml: must be ClusterIP (internal only)"
        )
    if redis_selector and all(
        redis_labels.get(k) == v for k, v in redis_selector.items()
    ):
        passes.append(
            "k8s/redis-service.yaml: selector matches Redis Deployment labels"
        )
    else:
        failures.append(
            "k8s/redis-service.yaml: selector does not match "
            "Redis Deployment labels"
        )

    redis_pvc = manifests.get("redis-pvc.yaml", {})
    storage = (
        redis_pvc.get("spec", {})
        .get("resources", {})
        .get("requests", {})
        .get("storage")
    )
    if storage:
        passes.append(
            f"k8s/redis-pvc.yaml: storage requested ({storage})"
        )
    else:
        failures.append("k8s/redis-pvc.yaml: storage request missing")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="repository root (default: parent of scripts/)",
    )
    args = parser.parse_args(argv)

    failures: list[str] = []
    passes: list[str] = []
    _check_dockerfile(args.root, failures, passes)
    _check_compose(args.root, failures, passes)
    _check_k8s(args.root, failures, passes)

    for line in passes:
        print(f"  PASS {line}")
    for line in failures:
        print(f"  FAIL {line}")
    print(f"validate_iac: {len(passes)} passed, {len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
