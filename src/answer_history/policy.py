"""Historico de respostas somente na nuvem paga (gaps #346).

Decisao comercial do dono em 2026-12-21: respostas guardadas apenas
na nuvem paga. Nesta fase gratuita nao existe upload real para
nuvem paga nem cobranca: esta camada e a trava/desenho.

Regras:
- A resposta pode ser exibida na sessao (prova de valor).
- Historico/respostas salvas, busca posterior, sincronizacao entre
  aparelhos e exportacao completa exigem plano de nuvem paga E
  consentimento explicito para subir dados/respostas ao servidor
  particular/nuvem. Sem os dois, nada e persistido (fail-closed).
- Demonstracao e uso local nao prometem historico persistente:
  fechar/encerrar a sessao pode perder a resposta nao salva.
- Contadores da demonstracao e metadados da conta nao sao
  respostas salvas e seguem existindo; aprendizado isolado so com
  consentimento proprio, sem guardar o texto das respostas.

Quando a nuvem paga existir (aprovacao e gateway do dono): guardar
somente com consentimento revogavel, isolamento por conta, cifragem
em transito/repouso, exclusao pelo titular e retencao declarada
(LGPD). Ate la, save_answer sempre recusa.
"""
from __future__ import annotations

PAID_CLOUD_PLANS = ("paid_cloud", "nuvem_paga")


def can_save_answers(plan: str | None,
                     explicit_consent: bool) -> bool:
    """True somente com nuvem paga + consentimento explicito."""
    return plan in PAID_CLOUD_PLANS and explicit_consent is True


def answer_history_status(plan: str | None = None,
                          explicit_consent: bool = False) -> dict:
    allowed = can_save_answers(plan, explicit_consent)
    return {
        "saved": False,
        "requires": "paid_cloud",
        "consent_required": True,
        "available": allowed,
        "message": (
            "Resposta exibida somente nesta sessao. Historico, "
            "busca posterior, sincronizacao entre aparelhos e "
            "exportacao completa sao da nuvem paga, com "
            "consentimento explicito. Fechar ou encerrar a sessao "
            "pode perder a resposta nao salva."),
    }


def save_answer(account: str, question: str, answer: str,
                plan: str | None = None,
                explicit_consent: bool = False) -> dict:
    """Trava fail-closed: nenhum upload real nesta fase."""
    if not can_save_answers(plan, explicit_consent):
        raise PermissionError(
            "historico de respostas somente na nuvem paga, "
            "com consentimento explicito")
    raise PermissionError(
        "nuvem paga ainda nao esta disponivel nesta fase")
