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

import shutil
import socket
import threading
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


def build_plan(config: DesktopConfig) -> LaunchPlan:
    port = config.port or free_loopback_port(config.host)
    return LaunchPlan(
        host=config.host,
        port=port,
        url=f"http://{config.host}:{port}",
        data_dir=str(config.data_dir),
        warnings=config.warnings,
    )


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
    plan = build_plan(config)
    (server_runner or _default_server_runner)(plan)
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
