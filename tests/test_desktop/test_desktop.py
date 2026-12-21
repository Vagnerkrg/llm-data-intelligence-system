"""Testes do app PC nativo (#259): config local, limites, papéis, launcher."""
import pytest

from src.desktop.config import DesktopConfig, can, default_data_dir
from src.desktop.launcher import (ServerUnavailable, WindowUnavailable,
                                  build_plan, friendly_error_html, launch)


def test_loopback_default_and_ephemeral_port(tmp_path):
    cfg = DesktopConfig.from_env({"PERGUNTA_AI_DATA_DIR": str(tmp_path)})
    assert cfg.host == "127.0.0.1" and cfg.port == 0 and cfg.warnings == ()
    plan = build_plan(cfg)
    assert plan.url.startswith("http://127.0.0.1:") and plan.port > 0


def test_lan_requires_explicit_opt_in_with_warning(tmp_path):
    env = {"PERGUNTA_AI_DATA_DIR": str(tmp_path),
           "PERGUNTA_AI_DESKTOP_HOST": "0.0.0.0"}
    with pytest.raises(ValueError):
        DesktopConfig.from_env(env)
    cfg = DesktopConfig.from_env({**env, "PERGUNTA_AI_DESKTOP_ALLOW_LAN": "1"})
    assert cfg.warnings and "rede local" in cfg.warnings[0]


def test_limits_uncalibrated_by_default_configurable(tmp_path):
    cfg = DesktopConfig.from_env({"PERGUNTA_AI_DATA_DIR": str(tmp_path)})
    assert not cfg.limits_calibrated()
    # Sem limite configurado, arquivo grande não é bloqueado por número
    # inventado; padrão final depende da medição #249.
    assert cfg.check_upload("base.xlsx", 10**12, 0, 0) == []
    cfg2 = DesktopConfig.from_env({
        "PERGUNTA_AI_DATA_DIR": str(tmp_path),
        "PERGUNTA_AI_DESKTOP_MAX_FILE_BYTES": "100",
        "PERGUNTA_AI_DESKTOP_MAX_FILES": "1",
        "PERGUNTA_AI_DESKTOP_MAX_TOTAL_BYTES": "150",
    })
    assert cfg2.limits_calibrated()
    assert cfg2.check_upload("a.csv", 101, 0, 0)
    assert cfg2.check_upload("a.csv", 10, 1, 10)
    assert cfg2.check_upload("a.csv", 100, 0, 100)
    with pytest.raises(ValueError):
        DesktopConfig.from_env({"PERGUNTA_AI_DESKTOP_MAX_FILES": "0"})


def test_unsupported_format_refused_clearly(tmp_path):
    cfg = DesktopConfig(data_dir=tmp_path)
    assert cfg.check_upload("malware.exe", 1, 0, 0)
    for ok in ("a.csv", "a.xlsx", "a.pdf", "a.docx", "a.txt", "a.md"):
        assert cfg.check_upload(ok, 1, 0, 0) == []


def test_roles_member_cannot_delete_or_manage_users():
    assert can("owner", "manage_license") and can("admin", "manage_users")
    assert can("member", "ask") and can("member", "upload")
    assert not can("member", "delete_file")
    assert not can("member", "manage_users")
    assert can("read_only", "ask") and not can("read_only", "upload")
    assert not can("desconhecido", "ask")


def test_contexts_isolated_and_session_cache_separate(tmp_path):
    cfg = DesktopConfig(data_dir=tmp_path)
    cfg.ensure_dirs()
    assert cfg.context_dir("personal") != cfg.context_dir("corporate")
    assert cfg.session_cache_dir != cfg.database_dir
    with pytest.raises(ValueError):
        cfg.context_dir("outro")


def test_windows_data_dir_under_localappdata():
    path = default_data_dir({"LOCALAPPDATA": r"C:\Users\cliente\AppData\Local"},
                            platform="nt")
    assert path.name == "PerguntaAi" and "AppData" in str(path)


def test_launch_opens_own_window_never_browser_and_clears_session(tmp_path):
    cfg = DesktopConfig(data_dir=tmp_path)
    seen = {}
    plan = launch(
        config=cfg,
        server_runner=lambda p: seen.setdefault("server", p),
        window=lambda url: seen.setdefault("window", url),
    )
    assert seen["window"] == plan.url and seen["server"].host == "127.0.0.1"
    assert not cfg.session_cache_dir.exists()  # cache de sessão apagado
    assert cfg.database_dir.exists()  # base do cliente preservada


def test_window_unavailable_is_clear_error_not_browser(tmp_path, monkeypatch):
    import src.desktop.launcher as launcher
    monkeypatch.setitem(__import__("sys").modules, "webview", None)
    with pytest.raises(WindowUnavailable):
        launcher._default_window("http://127.0.0.1:1")


def test_server_failure_is_clear_not_silent_window(tmp_path):
    cfg = DesktopConfig(data_dir=tmp_path)
    def boom(plan):
        raise ImportError("modulo ausente no exe")
    with pytest.raises(ServerUnavailable):
        launch(config=cfg, server_runner=boom, window=lambda url: None)
    assert (tmp_path / "logs" / "pergunta-ai.log").exists()


def test_friendly_error_has_actions_no_raw_error(tmp_path, monkeypatch):
    monkeypatch.delenv("PERGUNTA_AI_TEST_MODE", raising=False)
    html = friendly_error_html("ERR_CONNECTION_REFUSED traceback secreto")
    assert "Tentar novamente" in html and "Fechar" in html
    assert "ERR_CONNECTION_REFUSED" not in html and "secreto" not in html
    monkeypatch.setenv("PERGUNTA_AI_TEST_MODE", "1")
    assert "ERR_CONNECTION_REFUSED" in friendly_error_html("ERR_CONNECTION_REFUSED")
