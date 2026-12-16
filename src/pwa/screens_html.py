"""Telas reais renderizadas com a identidade oficial (issue #257).

Fecha o gap deixado pelo PR #301 (que entregou só tokens/spec em
``src/pwa/design.py``): aqui as seis telas do critério de aceite viram
HTML real, acessível e testável, usando os tokens oficiais — PWA
(login, inicial, pergunta com fontes) e on-premise/PC (login com
privacidade, painel com menu lateral, upload + plano).

Regras honestas, sem exceção:
- Nenhum preço, número ou dado inventado: plano mostra "R$ —" e só
  limites vindos do modelo real (``plan_screen``); dado de exemplo é
  sempre rotulado "Exemplo".
- Resposta sem fontes não é renderizada como resposta: levanta
  ``ValueError`` (fonte é obrigatória, critério da issue).
- Todo texto vindo de fora (pergunta, resposta, nome de arquivo,
  fonte) é escapado — sem injeção de HTML.
- Logo oficial sem redesenho: "?" em gradiente azul/ciano,
  "Pergunta" branco, "aí" ciano, slogan do Vagner.
- Acessibilidade: lang pt-BR, foco visível, ``prefers-reduced-motion``,
  alvos >= 44px, labels ligados aos campos, aria nos medidores/menu.
Stdlib apenas; nenhum segredo/detalhe de acesso em tela.
"""
from __future__ import annotations

import html

from src.pwa.design import BRAND_NAME, LOGO_SYMBOL, LOGO_WORDMARK, SLOGAN, TOKENS

PRICE_PLACEHOLDER = "R$ —"  # preço final fora de escopo (#213/#255)
PC_MENU = ("Início", "Perguntar", "Arquivos", "Histórico", "Plano",
           "Configurações")


def _esc(value) -> str:
    return html.escape(str(value), quote=True)


def logo_html() -> str:
    """Logo oficial: símbolo gradiente + wordmark, sem redesenho."""
    (w1, c1), (w2, c2) = LOGO_WORDMARK
    return (
        f'<span class="pa-logo" role="img" aria-label="{_esc(BRAND_NAME)}">'
        f'<span class="pa-logo-symbol" aria-hidden="true">{_esc(LOGO_SYMBOL)}</span>'
        f'<span style="color:{c1}">{_esc(w1)}</span>'
        f'<span style="color:{c2}">&nbsp;{_esc(w2)}</span></span>'
    )


def base_css() -> str:
    """CSS compartilhado PWA + PC, derivado só dos tokens oficiais."""
    t = TOKENS
    vars_css = ";".join(f"{k}:{v}" for k, v in t.css_variables().items())
    return (
        f":root{{{vars_css}}}"
        f"body{{background:{t.background};color:{t.text};"
        f"font-family:{t.font_family};margin:0}}"
        f".pa-card{{background:{t.surface};border:1px solid {t.border};"
        f"border-radius:{t.radius_card}px;padding:{t.spacing_unit * 3}px}}"
        f".pa-logo-symbol{{background:{t.gradient_brand};"
        "-webkit-background-clip:text;background-clip:text;color:transparent;"
        "font-weight:800}"
        f".pa-cta{{background:{t.gradient_action};color:{t.on_accent};"
        f"border:0;border-radius:{t.radius_control}px;font-weight:700;"
        f"min-height:{t.min_touch_target_px}px;padding:0 20px;cursor:pointer}}"
        f"a,button,input,textarea,select{{min-height:{t.min_touch_target_px}px}}"
        f":focus-visible{{outline:{t.focus_ring};outline-offset:2px}}"
        f".pa-muted{{color:{t.muted}}}"
        f".pa-meter{{background:{t.surface_alt};border-radius:999px;height:10px}}"
        f".pa-meter-fill{{background:{t.gradient_action};height:10px;"
        "border-radius:999px}"
        "@media (prefers-reduced-motion: reduce){"
        "*{animation:none!important;transition:none!important}}"
    )


def _page(title: str, body: str) -> str:
    return (
        '<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<meta name="theme-color" content="{TOKENS.background}">'
        '<link rel="manifest" href="/manifest.webmanifest">'
        '<link rel="icon" type="image/png" sizes="32x32" '
        'href="/assets/branding/app/favicon-32.png">'
        '<link rel="icon" type="image/png" sizes="16x16" '
        'href="/assets/branding/app/favicon-16.png">'
        '<link rel="apple-touch-icon" sizes="180x180" '
        'href="/assets/branding/app/apple-touch-180.png">'
        '<meta property="og:image" '
        'content="/assets/branding/redes/og-1200x630.png">'
        f"<title>{_esc(title)} · {_esc(BRAND_NAME)}</title>"
        f"<style>{base_css()}</style></head><body>{body}</body></html>"
    )


def _login_form(action: str) -> str:
    return (
        f'<form method="post" action="{_esc(action)}">'
        '<label for="pa-email">E-mail</label>'
        '<input id="pa-email" name="email" type="email" '
        'autocomplete="email" required>'
        '<label for="pa-senha">Senha</label>'
        '<input id="pa-senha" name="password" type="password" '
        'autocomplete="current-password" required>'
        '<button class="pa-cta" type="submit">Entrar</button></form>'
    )


def render_pwa_login() -> str:
    body = (
        '<main class="pa-card">' + logo_html()
        + f'<p class="pa-muted">{_esc(SLOGAN)}</p><h1>Entrar</h1>'
        + _login_form("/api/v1/auth/login")
        + '<p><a href="/cadastro">Criar conta grátis</a></p>'
        + '<p><a href="/cadastro">Teste o beta sem cartão</a></p></main>'
    )
    return _page("Entrar", body)


def render_pc_login() -> str:
    body = (
        '<main class="pa-card">' + logo_html()
        + f'<p class="pa-muted">{_esc(SLOGAN)}</p><h1>Entrar</h1>'
        + '<p role="note">Privacidade: seus dados ficam neste computador.</p>'
        + _login_form("/api/v1/auth/login") + "</main>"
    )
    return _page("Entrar", body)


def _meter(label: str, used: int, limit) -> str:
    """Medidor do plano só com números reais do modelo; sem inventar."""
    if limit is None:
        return f'<p>{_esc(label)}: {_esc(used)} / ilimitado</p>'
    pct = 0 if not limit else min(round(used / limit * 100), 100)
    return (
        f'<p>{_esc(label)}: {_esc(used)} / {_esc(limit)}</p>'
        f'<div class="pa-meter" role="progressbar" aria-label="{_esc(label)}" '
        f'aria-valuenow="{_esc(used)}" aria-valuemin="0" '
        f'aria-valuemax="{_esc(limit)}">'
        f'<div class="pa-meter-fill" style="width:{pct}%"></div></div>'
    )


def render_pwa_home(*, suggestions=(), ready_file=None,
                    questions_used=None, questions_limit=None) -> str:
    items = "".join(
        f'<li><button type="button">{_esc(s)}</button></li>'
        for s in suggestions)
    file_html = (f'<p>Arquivo pronto: {_esc(ready_file)}</p>'
                 if ready_file else "<p>Nenhum arquivo pronto ainda.</p>")
    meter = (_meter("Perguntas do plano", questions_used, questions_limit)
             if questions_used is not None else "")
    body = (
        '<main class="pa-card">' + logo_html()
        + "<h1>O que você quer saber hoje?</h1>"
        + '<form method="post" action="/api/v1/ask">'
        + '<label for="pa-pergunta">Sua pergunta</label>'
        + '<textarea id="pa-pergunta" name="question" required></textarea>'
        + '<button class="pa-cta" type="submit">Perguntar</button></form>'
        + (f"<ul>{items}</ul>" if items else "")
        + file_html + meter + "</main>"
    )
    return _page("Início", body)


def render_pwa_answer(*, question: str, answer: str, sources,
                      example: bool = False) -> str:
    """Pergunta com fontes: sem fonte, não há resposta renderizada."""
    sources = tuple(sources or ())
    if not sources:
        raise ValueError("resposta sem fontes nao pode ser exibida")
    src = "".join(f"<li>{_esc(s)}</li>" for s in sources)
    label = '<p class="pa-muted">Exemplo</p>' if example else ""
    body = (
        '<main class="pa-card">' + logo_html() + label
        + f"<h1>{_esc(question)}</h1><p>{_esc(answer)}</p>"
        + f"<h2>Fontes</h2><ul>{src}</ul></main>"
    )
    return _page("Resposta com fontes", body)


def render_pc_panel(*, active: str = "Início", ready_file=None) -> str:
    if active not in PC_MENU:
        raise ValueError(f"item de menu desconhecido: {active!r}")
    nav = "".join(
        f'<li><a href="#"{" aria-current=\"page\"" if item == active else ""}>'
        f"{_esc(item)}</a></li>" for item in PC_MENU)
    file_html = (f'<p>Arquivo pronto: {_esc(ready_file)}</p>'
                 if ready_file else "<p>Nenhum arquivo pronto ainda.</p>")
    body = (
        '<div class="pa-card"><header>' + logo_html() + "</header>"
        + f'<nav aria-label="Menu principal"><ul>{nav}</ul></nav>'
        + "<main><h1>O que você quer saber hoje?</h1>"
        + '<form method="post" action="/api/v1/ask">'
        + '<label for="pa-pergunta">Sua pergunta</label>'
        + '<textarea id="pa-pergunta" name="question" required></textarea>'
        + '<button class="pa-cta" type="submit">Perguntar</button></form>'
        + file_html + "</main></div>"
    )
    return _page("Painel", body)


def render_pc_upload_plan(*, plan_name: str, limits=(),
                          example: bool = False) -> str:
    """Upload + plano/limites: preço é placeholder, nunca inventado."""
    meters = "".join(_meter(lbl, used, lim) for lbl, used, lim in limits)
    label = '<p class="pa-muted">Exemplo</p>' if example else ""
    body = (
        '<main class="pa-card">' + logo_html() + label
        + "<h1>Arquivos e plano</h1>"
        + '<form method="post" enctype="multipart/form-data" '
        + 'action="/api/v1/files">'
        + '<label for="pa-arquivo">Enviar arquivo</label>'
        + '<input id="pa-arquivo" name="file" type="file" required>'
        + '<button class="pa-cta" type="submit">Enviar</button></form>'
        + f"<h2>Plano {_esc(plan_name)}</h2>"
        + f"<p>Preço: {_esc(PRICE_PLACEHOLDER)}</p>" + meters + "</main>"
    )
    return _page("Arquivos e plano", body)


RENDERERS = {
    "pwa_login": render_pwa_login,
    "pwa_home": render_pwa_home,
    "pwa_answer": render_pwa_answer,
    "pc_login": render_pc_login,
    "pc_panel": render_pc_panel,
    "pc_upload_plan": render_pc_upload_plan,
}
