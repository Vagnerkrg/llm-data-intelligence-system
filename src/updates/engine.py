"""Atualizacoes com aviso no app (issue #276) - canal declarado.

Definicao do dono (2026-12-13): nenhuma versao sai sem aprovacao
do Vagner; app PC avisa e atualiza com um clique preservando dados,
celular avisa (loja/in-app), SaaS atualiza no servidor. Este modulo
so decide e planeja: nao baixa, nao instala, nao publica release e
nao contata fonte externa. Sem segredo no pacote; download so de
fonte oficial quando a integracao real for aprovada.
"""
from __future__ import annotations

PRODUCTS = ("pc_exe", "celular_saas", "extensao_qr")
FORBIDDEN = ("senha", "password", "secret", "token", "chave", "api_key")


def _ver(v):
    try:
        return tuple(int(x) for x in str(v).strip().split("."))
    except (ValueError, AttributeError):
        return None


class UpdateChannel:
    def __init__(self, latest=None):
        # latest: dict produto -> {version, changelog, critical, approved}
        self.latest = dict(latest or {})

    def publish(self, product, version, changelog, owner_approved=False, critical=False):
        if product not in PRODUCTS or _ver(version) is None:
            return {"status": "insufficient_data"}
        if any(k in str(changelog or "").casefold() for k in FORBIDDEN):
            return {"status": "rejected_secret"}
        if not owner_approved:
            return {"published": False, "reason": "owner_approval_required"}
        self.latest[product] = {
            "version": str(version), "changelog": str(changelog or ""),
            "critical": bool(critical), "approved": True,
        }
        return {"published": True, "product": product, "version": str(version)}

    def check(self, product, current_version, postponed=False):
        info = self.latest.get(product)
        cur, new = _ver(current_version), _ver(info["version"]) if info else None
        if product not in PRODUCTS or cur is None or new is None or not info.get("approved"):
            return {"status": "insufficient_data", "update_available": False}
        if new <= cur:
            return {"update_available": False, "version": current_version}
        if postponed and not info.get("critical"):
            return {"update_available": True, "action": "postponed",
                    "version": info["version"], "changelog": info["changelog"]}
        action = {"pc_exe": "notify_one_click", "celular_saas": "notify_store_in_app",
                  "extensao_qr": "notify_in_app"}[product]
        return {"update_available": True, "action": action,
                "version": info["version"], "changelog": info["changelog"],
                "critical": bool(info.get("critical")),
                "preserve_data": True, "rollback_on_failure": True,
                "silent_install": False}

    def plan_install(self, product, consent=False, integrity_ok=False):
        # PC nunca atualiza silenciosamente; integridade antes de instalar.
        if product not in PRODUCTS:
            return {"status": "insufficient_data"}
        if product == "pc_exe" and not consent:
            return {"allowed": False, "reason": "consent_required"}
        if not integrity_ok:
            return {"allowed": False, "reason": "integrity_check_required",
                    "rollback_on_failure": True}
        return {"allowed": True, "product": product, "preserve_data": True,
                "rollback_on_failure": True, "source": "official_only"}
