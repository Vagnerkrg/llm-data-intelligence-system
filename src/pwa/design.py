"""Identidade visual oficial Pergunta aí (issue #257).

Tokens compartilhados PWA + on-premise, fiéis aos mockups aprovados
(2026-12-13) e à logo oficial: símbolo "?" gradiente azul/ciano,
"Pergunta" branco, "aí" ciano, slogan do Vagner. Sem preço/dado
inventado; exemplos rotulados. Acessibilidade é requisito, não enfeite.
"""
from dataclasses import dataclass

BRAND_NAME = "Pergunta aí"
SLOGAN = "inteligência dos seus dados nas suas mãos"
LOGO_SYMBOL = "?"
LOGO_WORDMARK = (("Pergunta", "#e8eefc"), ("aí", "#38bdf8"))

@dataclass(frozen=True)
class DesignTokens:
    background: str = "#0b1220"
    surface: str = "#101b31"
    surface_alt: str = "#122544"
    border: str = "#24365c"
    text: str = "#e8eefc"
    muted: str = "#93a4c4"
    accent_teal: str = "#2dd4bf"
    accent_blue: str = "#38bdf8"
    accent_violet: str = "#a78bfa"
    on_accent: str = "#04222b"
    success: str = "#34d399"
    warning: str = "#fbbf24"
    danger: str = "#f87171"
    font_family: str = 'Inter, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif'
    radius_card: int = 16
    radius_control: int = 12
    spacing_unit: int = 8
    focus_ring: str = "2px solid #38bdf8"
    reduced_motion: bool = True
    min_touch_target_px: int = 44
    @property
    def gradient_brand(self): return f"linear-gradient(92deg,{self.accent_teal},{self.accent_blue} 55%,{self.accent_violet})"
    @property
    def gradient_action(self): return f"linear-gradient(92deg,{self.accent_teal},{self.accent_blue})"
    def css_variables(self):
        return {f"--pa-{k.replace('_','-')}": str(v) for k, v in self.__dict__.items()}
    def validate(self):
        errors=[]
        for k,v in self.__dict__.items():
            if isinstance(v,str) and v.startswith("#") and len(v)!=7: errors.append(k)
        if self.min_touch_target_px < 44: errors.append("touch target < 44px")
        if not self.reduced_motion: errors.append("reduced motion required")
        return errors

TOKENS = DesignTokens()

@dataclass(frozen=True)
class ScreenSpec:
    key: str; client: str; title: str; elements: tuple; example_data_labelled: bool = True
    def validate(self):
        e=[]
        if self.client not in ("pwa","on_premise"): e.append("client")
        if not self.elements: e.append("elements")
        return e

SCREENS = (
 ScreenSpec("pwa_login","pwa","Entrar",("logo_oficial","slogan","email","senha","criar_conta_gratis","teste_beta_sem_cartao")),
 ScreenSpec("pwa_home","pwa","O que você quer saber hoje?",("caixa_pergunta","sugestoes","arquivo_pronto","medidor_plano")),
 ScreenSpec("pwa_answer","pwa","Resposta com fontes",("resposta","fontes_obrigatorias","grafico","exemplo_rotulado")),
 ScreenSpec("pc_login","on_premise","Entrar",("logo_oficial","privacidade_dados_neste_computador","email","senha")),
 ScreenSpec("pc_panel","on_premise","Painel",("menu_lateral:inicio,perguntar,arquivos,historico,plano,configuracoes","caixa_pergunta","arquivo_pronto")),
 ScreenSpec("pc_upload_plan","on_premise","Arquivos e plano",("upload","plano_limites_sem_preco_inventado","exemplo_rotulado")),
)
def screens_for(client): return tuple(s for s in SCREENS if s.client==client)
