import pytest

from src.pwa.shell import Route, ShellConfig, state_view


def test_default_shell_is_valid_and_dark():
    config = ShellConfig()
    assert config.validate() == []
    assert config.default_theme == "dark"


def test_duplicate_routes_are_rejected():
    config = ShellConfig(routes=(Route("/", "A"), Route("/", "B")))
    assert any("unique" in error for error in config.validate())


def test_invalid_theme_is_rejected():
    assert ShellConfig(default_theme="neon").validate()


def test_navigation_hides_auth_routes_when_logged_out():
    paths = [item["path"] for item in ShellConfig().navigation(authenticated=False)]
    assert "/login" in paths
    assert "/perguntar" not in paths


def test_navigation_shows_app_routes_when_logged_in():
    paths = [item["path"] for item in ShellConfig().navigation(authenticated=True)]
    assert "/perguntar" in paths
    assert "/arquivos" in paths


def test_unknown_context_is_rejected():
    with pytest.raises(ValueError):
        ShellConfig().navigation(authenticated=True, context="admin")


def test_resolve_redirects_to_login_when_needed():
    result = ShellConfig().resolve("/conta", authenticated=False)
    assert result["redirect"] == "/login"


def test_resolve_unknown_path_is_error_state():
    result = ShellConfig().resolve("/nao-existe", authenticated=True)
    assert result["state"] == "error"
    assert result["reason"] == "not_found"


def test_state_view_retry_only_for_error_and_offline():
    assert state_view("error")["retry"] is True
    assert state_view("offline")["retry"] is True
    assert state_view("loading")["retry"] is False
    assert state_view("empty")["message"]


def test_state_view_rejects_unknown_state():
    with pytest.raises(ValueError):
        state_view("exploded")
