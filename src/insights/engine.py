"""Insights proativos a partir das perguntas (issue #267).

Regra do dono: nunca roubar nem vazar informacao do cliente; recolher
so ideias/temas para futuras propostas de melhoria. Consentimento
explicito por conta, isolamento total entre contas e entre pessoal x
corporativo, numeros sempre com fonte, insufficient_data sem dado.
Nenhuma acao automatica: insight e sugestao, nunca decisao.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

THEMES = {
    "consumo": ("consumo", "gasto", "litros", "quantidade", "uso"),
    "fornecedores": ("fornecedor", "compra", "preco", "negociar"),
    "vendas": ("venda", "receita", "cliente", "margem"),
    "desperdicio": ("perda", "desperdicio", "atraso", "estoque"),
}


def classify_theme(question: str) -> str:
    q = (question or "").casefold()
    for theme, words in THEMES.items():
        if any(w in q for w in words):
            return theme
    return "outros"


@dataclass
class AccountLearning:
    consent: bool = False
    themes: Counter = field(default_factory=Counter)
    observations: list = field(default_factory=list)
    silenced: set = field(default_factory=set)
    feedback: Counter = field(default_factory=Counter)


class InsightsEngine:
    """Aprendizado isolado por (conta, contexto). Sem consentimento,
    nada e registrado nem gerado."""

    def __init__(self, min_observations=2):
        self.min_observations = min_observations
        self._accounts = {}

    def _key(self, account, context):
        if context not in ("personal", "corporate"):
            raise ValueError("contexto invalido")
        return (account, context)

    def _state(self, account, context):
        return self._accounts.setdefault(
            self._key(account, context), AccountLearning())

    def set_consent(self, account, context, enabled, erase=False):
        st = self._state(account, context)
        st.consent = bool(enabled)
        if erase:
            st.themes.clear(); st.observations.clear()
            st.silenced.clear(); st.feedback.clear()
        return {"account": account, "context": context,
                "consent": st.consent, "erased": bool(erase)}

    def record_question(self, account, context, question, sources=None):
        st = self._state(account, context)
        if not st.consent:
            return {"recorded": False, "reason": "sem_consentimento"}
        theme = classify_theme(question)
        st.themes[theme] += 1
        # So tema + fontes citadas; nunca o conteudo bruto da pergunta.
        st.observations.append({"theme": theme,
                                "sources": list(sources or [])})
        return {"recorded": True, "theme": theme}

    def record_metric(self, account, context, metric, period, value,
                      source):
        st = self._state(account, context)
        if not st.consent:
            return {"recorded": False, "reason": "sem_consentimento"}
        if value is None or not source:
            return {"recorded": False, "reason": "insufficient_data"}
        st.observations.append({"theme": "consumo", "metric": metric,
                                "period": period, "value": float(value),
                                "sources": [source]})
        return {"recorded": True}

    def insights(self, account, context):
        st = self._state(account, context)
        if not st.consent:
            return {"status": "sem_consentimento", "insights": []}
        out = []
        # Consumo por metrica/periodo com fonte (ex.: litros de leite).
        series = defaultdict(list)
        for o in st.observations:
            if "metric" in o:
                series[o["metric"]].append(o)
        for metric, items in series.items():
            if len(items) < self.min_observations:
                continue
            total = sum(i["value"] for i in items)
            periods = sorted({i["period"] for i in items})
            out.append({
                "type": "consumo", "metric": metric, "total": total,
                "periods": periods,
                "sources": sorted({s for i in items
                                   for s in i["sources"]}),
                "confidence": "media" if len(items) < 4 else "alta",
                "proposal": ("Avaliar negociacao/previsao de %s com base "
                             "no consumo observado." % metric),
            })
        # Temas recorrentes (ideias, nao dados).
        for theme, count in st.themes.most_common():
            if count >= self.min_observations and theme != "outros":
                out.append({"type": "tema_recorrente", "theme": theme,
                            "questions": count, "sources": [],
                            "confidence": "media",
                            "proposal": ("Tema frequente nas perguntas: %s. "
                                         "Vale um resumo periodico."
                                         % theme)})
        out = [i for i in out if i["type"] not in st.silenced]
        if not out:
            return {"status": "insufficient_data", "insights": []}
        return {"status": "ok", "insights": out}

    def feedback(self, account, context, insight_type, action):
        st = self._state(account, context)
        if action == "silenciar":
            st.silenced.add(insight_type)
        elif action in ("aceitar", "dispensar"):
            st.feedback[action] += 1
        else:
            raise ValueError("acao invalida")
        return {"ok": True, "silenced": sorted(st.silenced)}
