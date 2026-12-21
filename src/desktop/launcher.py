"""Launcher do app PC nativo do Pergunta aí — issue #259.

Sobe a API local só em loopback (porta efêmera por padrão) e abre a
janela própria do aplicativo (pywebview). Nunca abre o navegador:
se a biblioteca de janela não estiver instalada, falha com mensagem
clara em vez de cair para o browser.

Honestidade de estado: este launcher é a base do .exe; o binário
Windows ainda NÃO foi buildado/testado em PC real (ver
docs/app-pc-exe.md). Não declarar ".exe pronto" antes disso (#249).
"""
from __future__ import annotations

import os
import shutil
import socket
import threading
import time
import traceback
import urllib.request
from dataclasses import dataclass

from src.desktop.config import APP_NAME, DesktopConfig


class WindowUnavailable(RuntimeError):
    """Janela nativa indisponível (dependência ausente no ambiente)."""


@dataclass(frozen=True)
class LaunchPlan:
    host: str
    port: int
    url: str
    data_dir: str
    warnings: tuple


def free_loopback_port(host: str = "127.0.0.1") -> int:
    with socket.socket() as sock:
        sock.bind((host, 0))
        return sock.getsockname()[1]


# Tela real do produto aberta na janela propria (nunca a raiz nem
# o navegador externo).
APP_PATH = "/app/pergunta.html"


def build_plan(config: DesktopConfig) -> LaunchPlan:
    port = config.port or free_loopback_port(config.host)
    return LaunchPlan(
        host=config.host,
        port=port,
        url=f"http://{config.host}:{port}{APP_PATH}",
        data_dir=str(config.data_dir),
        warnings=config.warnings,
    )


def wait_ready(plan: LaunchPlan, timeout: float = 30.0,
               connector=None) -> bool:
    """Espera a API local aceitar conexao antes de abrir a janela."""
    connect = connector or (
        lambda: socket.create_connection((plan.host, plan.port), 1))
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with connect():
                return True
        except OSError:
            time.sleep(0.2)
    return False


def _local_data_env(config: DesktopConfig) -> None:
    """Bases locais dentro da pasta do cliente, preservadas entre
    aberturas; nunca sobrescreve configuracao explicita do ambiente
    e nenhum segredo e criado ou registrado aqui."""
    defaults = {
        "LLM_USER_AUTH_DIR": config.database_dir / "user-auth",
        "LLM_APP_DATASETS_DIR": config.database_dir / "app-datasets",
        "LLM_CLIENT_LEARNING_DIR": config.database_dir / "client-learning",
        "LLM_COMPANION_DIR": config.database_dir / "companion",
    }
    for name, path in defaults.items():
        os.environ.setdefault(name, str(path))


class ServerUnavailable(RuntimeError):
    """API local nao subiu; detalhe tecnico fica no log local."""


def _log_error(config, exc) -> None:
    try:
        log_dir = config.data_dir / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        with open(log_dir / "pergunta-ai.log", "a", encoding="utf-8") as fh:
            fh.write(traceback.format_exc() if exc else "API local nao respondeu\n")
    except OSError:
        pass


def friendly_error_html(detail: str = "") -> str:
    """Tela bonita do produto; nunca erro tecnico cru ao cliente.
    Detalhe so em modo de teste explicito (PERGUNTA_AI_TEST_MODE=1)."""
    extra = ""
    if os.environ.get("PERGUNTA_AI_TEST_MODE") == "1" and detail:
        import html as _h
        extra = f"<pre>{_h.escape(detail)}</pre>"
    return f"""<!doctype html><html lang=pt-BR><meta charset=utf-8>
<title>{APP_NAME}</title><style>body{{font-family:Segoe UI,Arial,sans-serif;background:#07182e;color:#fff;display:grid;place-items:center;height:100vh;margin:0}}main{{max-width:480px;padding:32px;text-align:center}}h1{{color:#22d3ee}}button{{background:#0891b2;color:#fff;border:0;border-radius:10px;padding:12px 22px;margin:6px;font-size:16px;cursor:pointer}}button.sec{{background:transparent;border:1px solid #67e8f9}}pre{{text-align:left;white-space:pre-wrap;color:#fca5a5}}</style>
<main><h1>{APP_NAME}</h1><p>Não conseguimos iniciar agora.</p>
<p>Seus dados estão preservados neste computador. Tente novamente ou feche e abra o aplicativo outra vez.</p>
<button onclick="pywebview.api.retry()">Tentar novamente</button>
<button class=sec onclick="pywebview.api.close()">Fechar</button>{extra}</main></html>"""


def _default_server_runner(plan: LaunchPlan) -> threading.Thread:
    """API servida so em loopback. Importa o objeto app (nao string):
    no .exe congelado, import por string falha silencioso na thread."""
    import uvicorn
    from src.api.app import app

    config = uvicorn.Config(app, host=plan.host, port=plan.port,
                            log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    return thread


def wait_http_ready(plan: LaunchPlan, timeout: float = 90.0) -> bool:
    """Espera HTTP responder (nao so socket): import pesado do app
    pode levar bem mais que os antigos 30s no primeiro uso."""
    deadline = time.monotonic() + timeout
    url = f"http://{plan.host}:{plan.port}/health"
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as resp:
                if resp.status < 500:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def _default_window(url: str) -> None:
    try:
        import webview  # pywebview: janela própria, não navegador
    except ImportError as exc:
        raise WindowUnavailable(
            "janela nativa indisponível: instale requirements-desktop.txt "
            "(pywebview). O app PC não abre no navegador."
        ) from exc
    webview.create_window(APP_NAME, url)
    webview.start()


def _default_error_window(detail: str = "") -> str:
    """Janela de erro amigavel; retorna 'retry' ou 'close'."""
    try:
        import webview
    except ImportError as exc:
        raise WindowUnavailable(
            "janela nativa indisponível: instale requirements-desktop.txt "
            "(pywebview). O app PC não abre no navegador."
        ) from exc
    result = {"action": "close"}

    class _Api:
        def retry(self):
            result["action"] = "retry"
            webview.windows[0].destroy()

        def close(self):
            result["action"] = "close"
            webview.windows[0].destroy()

    webview.create_window(APP_NAME, html=friendly_error_html(detail),
                          js_api=_Api())
    webview.start()
    return result["action"]


def launch(config=None, server_runner=None, window=None) -> LaunchPlan:
    """Prepara dados locais, sobe a API local e abre a janela própria.

    ``server_runner``/``window`` injetáveis para teste sem rede/janela.
    Ao fechar, apaga só o cache de sessão; a base do cliente fica.
    """
    config = config or DesktopConfig.from_env()
    config.ensure_dirs()
    _local_data_env(config)
    plan = build_plan(config)
    try:
        while True:
            try:
                (server_runner or _default_server_runner)(plan)
            except Exception as exc:  # import/servidor falhou
                _log_error(config, exc)
                if server_runner is not None:
                    raise ServerUnavailable("API local nao iniciou") from exc
                if _default_error_window(str(exc)) == "retry":
                    plan = build_plan(config)
                    continue
                return plan
            if server_runner is None and not wait_http_ready(plan):
                _log_error(config, None)
                if _default_error_window("API local nao respondeu") == "retry":
                    plan = build_plan(config)
                    continue
                return plan
            (window or _default_window)(plan.url)
            return plan
    finally:
        shutil.rmtree(config.session_cache_dir, ignore_errors=True)


def main() -> int:
    try:
        launch()
    except WindowUnavailable as exc:
        print(str(exc))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
