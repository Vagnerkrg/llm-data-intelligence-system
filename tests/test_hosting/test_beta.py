import pytest

from src.hosting.beta import BetaTarget, redeploy_plan

SECRETS = ("LLM_API_KEY", "GROQ_API_KEY")


def ready_target(**over):
    base = dict(
        kind="moto_g7",
        public_url="https://beta.example.com",
        configured_secret_names=SECRETS,
        debug_disabled=True,
        health_verified=True,
        pwa_verified=True,
    )
    base.update(over)
    return BetaTarget(**base)


def test_ready_moto_g7_beta():
    target = ready_target()
    assert target.ready and target.blockers() == ()
    assert target.health_url() == "https://beta.example.com/health"
    assert target.pwa_url() == "https://beta.example.com/"


def test_paid_or_vps_kind_rejected():
    with pytest.raises(ValueError):
        BetaTarget(kind="vps")
    with pytest.raises(ValueError):
        BetaTarget(kind="paid_cloud")


def test_deploy_only_from_main():
    with pytest.raises(ValueError):
        ready_target(source_branch="feat/x")


def test_public_url_must_be_https_without_credentials():
    with pytest.raises(ValueError):
        ready_target(public_url="http://beta.example.com")
    with pytest.raises(ValueError):
        ready_target(public_url="https://user:pass@beta.example.com")
    with pytest.raises(ValueError):
        ready_target(public_url="https://beta.example.com/?debug=1")


def test_no_url_yet_is_blocker_not_ready():
    target = ready_target(public_url="")
    assert not target.ready
    assert "no_public_url_yet" in target.blockers()
    assert target.health_url() == ""


def test_free_tier_account_needs_owner_approval():
    target = ready_target(kind="free_tier")
    assert "account_not_approved_by_owner" in target.blockers()
    approved = ready_target(kind="free_tier", owner_approved_account=True)
    assert approved.ready


def test_moto_g7_needs_no_new_account():
    assert ready_target().ready  # owner_approved_account defaults False


def test_missing_secrets_reported_by_name_only():
    target = ready_target(configured_secret_names=("LLM_API_KEY",))
    assert target.blockers() == ("missing_secret:GROQ_API_KEY",)


def test_debug_and_unverified_checks_block():
    target = ready_target(debug_disabled=False, health_verified=False,
                          pwa_verified=False)
    assert target.blockers() == (
        "debug_enabled", "health_not_verified", "pwa_not_verified")


def test_public_status_has_no_secret_values():
    status = ready_target().public_status()
    assert status["ready"] is True
    assert status["required_secret_names"] == SECRETS
    assert set(status) == {
        "kind", "public_url", "health_url", "pwa_url", "source_branch",
        "required_secret_names", "blockers", "ready",
    }


def test_redeploy_plan_is_ordered_and_secret_free():
    plan = redeploy_plan(ready_target())
    assert plan[0].startswith("fetch main")
    assert any("/health" in step for step in plan)
    assert plan[-1].startswith("on failure, roll back")
    assert not any("pass" in step.lower() for step in plan)


def test_redeploy_plan_without_url_still_documented():
    plan = redeploy_plan(ready_target(public_url=""))
    assert any("GET /health" in step for step in plan)
