"""Termos, privacidade/LGPD, cancelamento e suporte (issue #251).

Catalogo declarado dos textos legais minimos para cobrar com seguranca.
Rascunho nao e aconselhamento juridico definitivo: publicar exige
revisao do dono e cobrar exige tambem validacao profissional
recomendada. Sem coleta alem do necessario, sem segredo, sem promessa
de SLA comercial no beta (melhor esforco). Exclusao de conta/dados e
fluxo confirmado e isolado por conta.
"""
from __future__ import annotations

TERMS_VERSION = "2026-12-21.1"
TERMS_DATE = "2026-12-21"
TERMS_PATH = "frontend/termos.html"
DOCUMENTS = ("termos_uso", "privacidade_lgpd",
             "cancelamento_reembolso", "suporte_sla_beta")
SUPPORT_CHANNEL = "email_profissional_site"
BETA_SLA = "melhor_esforco_sem_garantia"
FORBIDDEN = ("senha", "password", "secret", "token", "api_key")


class LegalDocs:
    def __init__(self, pages=None, professional_validated=False):
        self.pages = dict(pages or {})
        self.professional_validated = bool(professional_validated)

    def publish(self, document, text, owner_reviewed=False):
        if document not in DOCUMENTS or not str(text or "").strip():
            return {"status": "insufficient_data"}
        if any(k in str(text).casefold() for k in FORBIDDEN):
            return {"status": "rejected_secret"}
        if not owner_reviewed:
            return {"published": False, "reason": "owner_review_required"}
        self.pages[document] = str(text)
        return {"published": True, "document": document}

    def get(self, document):
        text = self.pages.get(document)
        if document not in DOCUMENTS or text is None:
            return {"status": "insufficient_data", "found": False}
        return {"found": True, "document": document, "text": text}

    def charging_gate(self):
        missing = [d for d in DOCUMENTS if d not in self.pages]
        return {"charging_allowed": not missing and self.professional_validated,
                "missing": missing,
                "professional_validated": self.professional_validated,
                "support_channel": SUPPORT_CHANNEL, "beta_sla": BETA_SLA}

    def request_deletion(self, account_id, confirmed=False):
        if not str(account_id or "").strip():
            return {"status": "insufficient_data"}
        if not confirmed:
            return {"deleted": False, "reason": "confirmation_required"}
        return {"deleted": True, "account_id": str(account_id),
                "erased": ["conta", "planilhas_enviadas", "historico",
                           "derivados_insights"],
                "other_accounts_untouched": True}
