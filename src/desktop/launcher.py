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


def _default_server_runner(plan: LaunchPlan) -> threading.Thread:
    """API existente (src.api.app:app) servida só na máquina local."""
    import uvicorn  # tardio: testes do plano não exigem o servidor

    thread = threading.Thread(
        target=uvicorn.run,
        kwargs={
            "app": "src.api.app:app",
            "host": plan.host,
            "port": plan.port,
            "log_level": "warning",
        },
        daemon=True,
    )
    thread.start()
    return thread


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


def launch(config=None, server_runner=None, window=None) -> LaunchPlan:
    """Prepara dados locais, sobe a API local e abre a janela própria.

    ``server_runner``/``window`` injetáveis para teste sem rede/janela.
    Ao fechar, apaga só o cache de sessão; a base do cliente fica.
    """
    config = config or DesktopConfig.from_env()
    config.ensure_dirs()
    _local_data_env(config)
    plan = build_plan(config)
    (server_runner or _default_server_runner)(plan)
    if server_runner is None:
        wait_ready(plan)
    try:
        (window or _default_window)(plan.url)
    finally:
        shutil.rmtree(config.session_cache_dir, ignore_errors=True)
    return plan


def main() -> int:
    try:
        launch()
    except WindowUnavailable as exc:
        print(str(exc))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
