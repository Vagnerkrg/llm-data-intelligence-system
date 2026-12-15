"""Open core / protecao do produto (issue #262) - plano declarado.

Decisao do dono (2026-12-13): vitrine publica para portfolio/vagas +
nucleo fechado com travas quando o produto estiver pronto. Gate da
issue: nenhuma mudanca de visibilidade ou licenca sem decisao
explicita do Vagner, e cada etapa com nova aprovacao dele. Este
modulo so classifica e planeja: nao muda visibilidade, nao cria
LICENSE, nao move codigo e nao contata provedor. A trava real de
receita e paywall no servidor (#255) + licenca por maquina (#209),
fail-closed, mesmo com codigo visivel.
"""
from __future__ import annotations

# Classificacao declarada: o que fica na vitrine publica e o que e
# nucleo comercial. Sem dado de cliente, sem segredo.
SHOWCASE = ("docs", "demo", "site", "readme", "exemplos_publicos")
CORE = ("motor_rag", "billing", "licenca_maquina", "insights", "desktop_exe")
FORBIDDEN = ("senha", "password", "secret", "token", "chave", "api_key")

STAGES = (
    {"stage": "classificar", "needs_owner_approval": False},
    {"stage": "licenca_proprietaria", "needs_owner_approval": True},
    {"stage": "separar_nucleo_privado", "needs_owner_approval": True},
    {"stage": "empacotar_on_premise", "needs_owner_approval": True},
    {"stage": "atualizar_vitrine", "needs_owner_approval": True},
)


class OpenCorePlan:
    def __init__(self, showcase=SHOWCASE, core=CORE):
        overlap = set(showcase) & set(core)
        if overlap:
            raise ValueError(f"classificacao ambigua: {sorted(overlap)}")
        self.showcase = tuple(showcase)
        self.core = tuple(core)

    def classify(self, component):
        name = str(component or "").strip().casefold()
        if not name or any(k in name for k in FORBIDDEN):
            return {"component": component, "status": "insufficient_data"}
        if name in self.showcase:
            return {"component": name, "zone": "vitrine_publica"}
        if name in self.core:
            return {"component": name, "zone": "nucleo_fechado"}
        return {"component": name, "status": "insufficient_data"}

    def plan(self):
        return {
            "model": "open_core",
            "showcase": list(self.showcase),
            "core": list(self.core),
            "revenue_locks": ["paywall_servidor_255", "licenca_maquina_209"],
            "visibility_changed": False,
            "license_created": False,
            "stages": [dict(s) for s in STAGES],
        }

    def can_execute(self, stage, owner_approved=False):
        for s in STAGES:
            if s["stage"] == stage:
                if s["needs_owner_approval"] and not owner_approved:
                    return {"allowed": False, "reason": "owner_approval_required"}
                return {"allowed": True, "stage": stage}
        return {"allowed": False, "reason": "unknown_stage"}
