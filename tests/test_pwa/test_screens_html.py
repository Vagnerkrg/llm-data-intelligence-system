"""Telas reais com identidade oficial (issue #257, gap pós-#301)."""
import re

import pytest

from src.pwa.design import SCREENS, TOKENS
from src.pwa.screens_html import (
    PC_MENU, PRICE_PLACEHOLDER, RENDERERS, base_css, logo_html,
    render_pc_login, render_pc_panel, render_pc_upload_plan,
    render_pwa_answer, render_pwa_home, render_pwa_login,
)

ALL_PAGES = [
    render_pwa_login(), render_pc_login(), render_pwa_home(),
    render_pwa_answer(question="Q?", answer="A.", sources=["planilha.xlsx"]),
    render_pc_panel(), render_pc_upload_plan(plan_name="Pessoal"),
]


def test_renderers_cover_every_screen_spec():
    assert set(RENDERERS) == {s.key for s in SCREENS}


def test_official_logo_and_slogan_everywhere():
    for page in ALL_PAGES:
        assert "Pergunta" in page and "aí" in page
        assert 'aria-label="Pergunta aí"' in page
        assert TOKENS.gradient_brand in page  # "?" gradiente oficial
    assert "inteligência dos seus dados" in render_pwa_login()
    assert "inteligência dos seus dados" in render_pc_login()
    assert "#38bdf8" in logo_html()  # "aí" ciano, sem redesenho


def test_accessibility_basics():
    css = base_css()
    assert "prefers-reduced-motion" in css and ":focus-visible" in css
    assert f"min-height:{TOKENS.min_touch_target_px}px" in css
    for page in ALL_PAGES:
        assert '<html lang="pt-BR">' in page
    login = render_pwa_login()
    assert '<label for="pa-email">' in login
    assert 'autocomplete="current-password"' in login


def test_pwa_login_scope():
    page = render_pwa_login()
    assert "Criar conta grátis" in page
    assert "Teste o beta sem cartão" in page


def test_pc_login_privacy_and_panel_menu():
    assert "dados ficam neste computador" in render_pc_login()
    panel = render_pc_panel(active="Arquivos")
    for item in PC_MENU:
        assert item in panel
    assert 'aria-current="page"' in panel
    with pytest.raises(ValueError):
        render_pc_panel(active="Inexistente")


def test_home_question_suggestions_file_and_meter():
    page = render_pwa_home(suggestions=["Quanto vendi?"],
                           ready_file="vendas.xlsx",
                           questions_used=3, questions_limit=10)
    assert "O que você quer saber hoje?" in page
    assert "Quanto vendi?" in page and "vendas.xlsx" in page
    assert 'role="progressbar"' in page and "3 / 10" in page


def test_answer_requires_sources_and_labels_example():
    with pytest.raises(ValueError):
        render_pwa_answer(question="Q?", answer="A.", sources=[])
    page = render_pwa_answer(question="Q?", answer="A.",
                             sources=["vendas.xlsx"], example=True)
    assert "Fontes" in page and "vendas.xlsx" in page and "Exemplo" in page


def test_no_invented_price_anywhere():
    for page in ALL_PAGES:
        assert not re.search(r"R\$\s*\d", page)  # só "R$ —"
    assert PRICE_PLACEHOLDER in render_pc_upload_plan(plan_name="Pessoal")


def test_user_text_is_escaped():
    page = render_pwa_answer(question="<script>x</script>", answer="<b>A</b>",
                             sources=["<i>f</i>"])
    assert "<script>" not in page and "&lt;script&gt;" in page
    home = render_pwa_home(ready_file='"><img src=x>')
    assert "<img" not in home


def test_upload_plan_limits_from_model_only():
    page = render_pc_upload_plan(
        plan_name="Pessoal",
        limits=[("Arquivos ativos", 2, 5), ("Perguntas/mês", 0, None)])
    assert 'type="file"' in page and "2 / 5" in page
    assert "0 / ilimitado" in page
