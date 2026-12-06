"""Tests for the CI/CD pipeline (V1.32 #154).

Covers: the workflow structure (stages, promotion chain, production
approval gate, one artifact per commit), artifact promotion and
rollback, post-deployment validation, and structured deployment
events.
"""

import json
from pathlib import Path

import pytest
import yaml

from src.deployment.notifications import (
    DEPLOYMENT_EVENTS,
    emit_deployment_event,
)
from src.deployment.post_deploy import (
    MetricSnapshot,
    Thresholds,
    validate_post_deploy,
)
from src.deployment.promotion import (
    Artifact,
    PromotionLog,
)

REPO_ROOT = Path(__file__).resolve().parents[2]

SHA = "a" * 40
OTHER_SHA = "b" * 40


def _artifact(tag: str = SHA) -> Artifact:
    return Artifact(
        image="llm-data-intelligence-system", tag=tag, commit_sha=tag
    )


def _workflow() -> dict:
    return yaml.safe_load(
        (REPO_ROOT / ".github" / "workflows" / "ci-cd.yml").read_text(
            encoding="utf-8"
        )
    )


# ---------------------------------------------------------------------------
# Workflow structure
# ---------------------------------------------------------------------------


def test_workflow_has_all_stages_in_order():
    jobs = _workflow()["jobs"]
    expected = [
        "lint",
        "test",
        "security",
        "iac-validate",
        "build",
        "smoke",
        "deploy-development",
        "deploy-testing",
        "deploy-staging",
        "deploy-production",
    ]
    assert list(jobs) == expected


def test_workflow_deploy_chain_needs_previous_stage():
    jobs = _workflow()["jobs"]
    assert jobs["deploy-testing"]["needs"] == "deploy-development"
    assert jobs["deploy-staging"]["needs"] == "deploy-testing"
    assert jobs["deploy-production"]["needs"] == "deploy-staging"
    assert jobs["build"]["needs"] == ["test", "security", "iac-validate"]


def test_workflow_production_is_a_protected_environment():
    job = _workflow()["jobs"]["deploy-production"]
    assert job["environment"] == "production"
    deploy_step = next(
        step
        for step in job["steps"]
        if "scripts/deploy.py" in step.get("run", "")
    )
    assert "--confirm-production" in deploy_step["run"]


def test_workflow_builds_one_artifact_tagged_with_the_commit_sha():
    build = _workflow()["jobs"]["build"]
    build_step = next(
        step for step in build["steps"] if "docker build" in step.get("run", "")
    )
    assert "${GITHUB_SHA}" in build_step["run"]
    # The deploy jobs reuse the same tag — they never rebuild.
    for job_name in (
        "deploy-development",
        "deploy-testing",
        "deploy-staging",
        "deploy-production",
    ):
        deploy_step = next(
            step
            for step in _workflow()["jobs"][job_name]["steps"]
            if "scripts/deploy.py" in step.get("run", "")
        )
        assert "${GITHUB_SHA}" in deploy_step["run"]


def test_workflow_triggers_on_main_and_v132_branches():
    on = _workflow()[True]  # YAML parses `on:` as boolean True
    branches = on["push"]["branches"]
    assert "main" in branches
    assert any("v1.32" in branch for branch in branches)


def test_workflow_build_pushes_image_to_ghcr():
    """The build job pushes the smoke-verified image to GHCR.

    Runners are ephemeral and never share a local image, so the
    deploy jobs pull this same tag from the registry instead of
    expecting it on their runner.
    """
    workflow = _workflow()
    assert workflow["permissions"]["packages"] == "write"
    build = workflow["jobs"]["build"]
    steps = build["steps"]
    push_step = next(
        step for step in steps if "docker push" in step.get("run", "")
    )
    assert "GHCR_IMAGE" in push_step["run"]
    assert "${GITHUB_SHA}" in push_step["run"]
    # The push happens after the smoke test, never before it.
    step_names = [step.get("name", "") for step in steps]
    assert step_names.index("Push image to GHCR (same artifact the deploys pull)") > step_names.index(
        "Smoke test the built image"
    )
    login_step = next(
        step
        for step in steps
        if step.get("uses", "").startswith("docker/login-action")
    )
    assert login_step["with"]["registry"] == "ghcr.io"


def test_workflow_deploy_jobs_prepare_env_and_pull_ghcr_image():
    """Every deploy job builds .env and pulls the GHCR image.

    `.env` is gitignored and never exists on a fresh runner, while
    Compose requires it (`env_file: .env`); the prepare step runs
    before deploy.py. The deploy step pulls the same artifact tag
    from GHCR instead of a local-only tag.
    """
    for job_name in (
        "deploy-development",
        "deploy-testing",
        "deploy-staging",
        "deploy-production",
    ):
        steps = _workflow()["jobs"][job_name]["steps"]
        runs = [step.get("run", "") for step in steps]
        env_step = next(
            step
            for step in steps
            if "scripts/ci_write_env.py" in step.get("run", "")
        )
        deploy_step = next(
            step
            for step in steps
            if "scripts/deploy.py" in step.get("run", "")
        )
        assert runs.index(env_step["run"]) < runs.index(deploy_step["run"])
        assert "${GHCR_IMAGE}:${GITHUB_SHA}" in deploy_step["run"]
        assert any(
            step.get("uses", "").startswith("docker/login-action")
            for step in steps
        )


# ---------------------------------------------------------------------------
# Promotion
# ---------------------------------------------------------------------------


def test_artifact_rejects_latest_tag():
    with pytest.raises(ValueError, match="commit SHA"):
        Artifact(image="llm-data-intelligence-system", tag="latest")


def test_promotion_follows_the_chain_with_the_same_artifact():
    log = PromotionLog()
    artifact = _artifact()
    log.promote(artifact, "development", "ci")
    log.promote(artifact, "testing", "ci")
    log.promote(artifact, "staging", "ci")
    promotion = log.promote(artifact, "production", "ci")
    assert promotion.environment == "production"
    assert log.current("production").artifact == artifact


def test_promotion_refuses_a_different_artifact():
    log = PromotionLog()
    log.promote(_artifact(SHA), "development", "ci")
    log.promote(_artifact(SHA), "testing", "ci")
    with pytest.raises(ValueError, match="same artifact"):
        log.promote(_artifact(OTHER_SHA), "staging", "ci")


def test_promotion_refuses_skipping_a_stage():
    log = PromotionLog()
    log.promote(_artifact(), "development", "ci")
    with pytest.raises(ValueError, match="no promotion recorded"):
        log.promote(_artifact(), "staging", "ci")


def test_rollback_restores_the_previous_artifact():
    log = PromotionLog()
    log.promote(_artifact(SHA), "development", "ci")
    log.promote(_artifact(OTHER_SHA), "development", "ci")
    rolled_back = log.rollback("development", "ci")
    assert rolled_back.artifact.tag == SHA
    assert rolled_back.status == "rolled-back"
    assert log.current("development").artifact.tag == SHA


def test_rollback_without_history_is_refused():
    log = PromotionLog()
    log.promote(_artifact(), "development", "ci")
    with pytest.raises(ValueError, match="no previous"):
        log.rollback("development", "ci")


def test_promotion_log_round_trips_through_json(tmp_path):
    log = PromotionLog()
    log.promote(_artifact(), "development", "ci")
    path = tmp_path / "promotions.json"
    log.save(path)
    loaded = PromotionLog.load(path)
    assert loaded.current("development").artifact == _artifact()
    assert json.loads(path.read_text(encoding="utf-8"))["promotions"]


# ---------------------------------------------------------------------------
# Post-deployment validation
# ---------------------------------------------------------------------------


def _before() -> MetricSnapshot:
    return MetricSnapshot(
        latency_p95_ms=400.0, error_rate=0.01, throughput_rps=50.0
    )


def _after(**overrides) -> MetricSnapshot:
    data = {"latency_p95_ms": 420.0, "error_rate": 0.01, "throughput_rps": 48.0}
    data.update(overrides)
    return MetricSnapshot(**data)


def test_post_deploy_healthy_version_passes():
    assert validate_post_deploy(_before(), _after()).passed


def test_post_deploy_latency_regression_fails():
    report = validate_post_deploy(_before(), _after(latency_p95_ms=600.0))
    assert not report.passed
    assert any(
        check.name == "latency_regression" and not check.passed
        for check in report.checks
    )


def test_post_deploy_error_rate_regression_fails():
    report = validate_post_deploy(_before(), _after(error_rate=0.05))
    assert not report.passed


def test_post_deploy_throughput_drop_fails():
    report = validate_post_deploy(_before(), _after(throughput_rps=30.0))
    assert not report.passed


def test_post_deploy_without_baseline_uses_absolute_thresholds():
    assert validate_post_deploy(None, _after()).passed
    report = validate_post_deploy(None, _after(error_rate=0.5))
    assert not report.passed


def test_post_deploy_report_serializes_to_json():
    report = validate_post_deploy(_before(), _after())
    assert json.loads(json.dumps(report.to_dict()))["passed"] is True


# ---------------------------------------------------------------------------
# Deployment events
# ---------------------------------------------------------------------------


def test_deployment_event_carries_no_secret():
    event = emit_deployment_event(
        "deployment_completed", "staging", SHA, {"image": "x"}
    )
    assert event["event"] == "deployment_completed"
    assert event["environment"] == "staging"
    assert event["artifact_tag"] == SHA
    assert event["timestamp"]
    assert json.dumps(event)  # JSON-serializable


def test_unknown_deployment_event_is_rejected():
    with pytest.raises(ValueError, match="unknown deployment event"):
        emit_deployment_event("deploy_now", "staging", SHA)


def test_all_documented_events_are_emittable():
    for name in DEPLOYMENT_EVENTS:
        assert emit_deployment_event(name, "testing", SHA)["event"] == name
