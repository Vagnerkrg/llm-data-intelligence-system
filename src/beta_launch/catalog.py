"""Lancamento do beta para a lista + pronto para cobrar (#253).

Convite so para quem entrou na lista do site (opt-in), sem spam,
com opt-out respeitado e limite de vagas do beta. Feedback
registrado e priorizado. Cobrar so quando TODOS os criterios
estiverem cumpridos E o Vagner assinar o checklist: qualidade
>= alvo, hospedagem estavel, gateway validado, termos
publicados, backup testado, suporte ativo. Sem evidencia, o
estado e insufficient_data; nenhum numero inventado, nenhum
segredo, nenhum gasto/conta/gateway nesta etapa.
"""
from __future__ import annotations

CRITERIA = ("qualidade_alvo", "hospedagem_estavel", "gateway_validado",
            "termos_publicados", "backup_testado", "suporte_ativo")
FORBIDDEN = ("senha", "password", "secret", "token", "api_key")


class BetaLaunch:
    def __init__(self, beta_limit=20):
        self.beta_limit = int(beta_limit)
        self.invited = {}
        self.opted_out = set()
        self.feedback = []
        self.evidence = {}
        self.owner_signed = False

    def invite(self, email, opted_in):
        email = str(email or "").strip().lower()
        if not email or "@" not in email:
            return {"status": "insufficient_data"}
        if not opted_in:
            return {"invited": False, "reason": "sem_opt_in_sem_spam"}
        if email in self.opted_out:
            return {"invited": False, "reason": "opt_out_respeitado"}
        if email in self.invited:
            return {"invited": False, "reason": "ja_convidado"}
        if len(self.invited) >= self.beta_limit:
            return {"invited": False, "reason": "beta_cheio",
                    "limit": self.beta_limit}
        self.invited[email] = {"onboarded": False}
        return {"invited": True, "email": email,
                "seats_used": len(self.invited),
                "limit": self.beta_limit}

    def opt_out(self, email):
        email = str(email or "").strip().lower()
        if not email:
            return {"status": "insufficient_data"}
        self.opted_out.add(email)
        self.invited.pop(email, None)
        return {"opted_out": True, "email": email}

    def onboard(self, email):
        email = str(email or "").strip().lower()
        if email not in self.invited:
            return {"status": "insufficient_data", "onboarded": False}
        self.invited[email]["onboarded"] = True
        return {"onboarded": True, "email": email}

    def record_feedback(self, email, text, priority=3):
        email = str(email or "").strip().lower()
        text = str(text or "").strip()
        if email not in self.invited or not text:
            return {"status": "insufficient_data"}
        if any(k in text.lower() for k in FORBIDDEN):
            return {"status": "rejected_secret"}
        item = {"email": email, "text": text,
                "priority": max(1, min(5, int(priority)))}
        self.feedback.append(item)
        return {"recorded": True, "priority": item["priority"]}

    def feedback_queue(self):
        return sorted(self.feedback, key=lambda f: f["priority"])

    def prove(self, criterion, evidence):
        if criterion not in CRITERIA or not str(evidence or "").strip():
            return {"status": "insufficient_data"}
        if any(k in str(evidence).lower() for k in FORBIDDEN):
            return {"status": "rejected_secret"}
        self.evidence[criterion] = str(evidence).strip()
        return {"proved": True, "criterion": criterion}

    def sign_checklist(self, owner):
        if str(owner or "").strip().lower() != "vagner":
            return {"signed": False, "reason": "gate_do_dono"}
        self.owner_signed = True
        return {"signed": True}

    def charge_readiness(self):
        missing = [c for c in CRITERIA if c not in self.evidence]
        if missing:
            return {"ready_to_charge": False, "missing": missing,
                    "owner_signed": self.owner_signed}
        if not self.owner_signed:
            return {"ready_to_charge": False, "missing": [],
                    "reason": "aguardando_assinatura_do_vagner"}
        return {"ready_to_charge": True, "missing": [],
                "owner_signed": True}

    def readiness(self):
        return {"criteria": list(CRITERIA),
                "beta_limit": self.beta_limit,
                "invited": len(self.invited),
                "feedback": len(self.feedback),
                "charge": self.charge_readiness(),
                "spam": False}
