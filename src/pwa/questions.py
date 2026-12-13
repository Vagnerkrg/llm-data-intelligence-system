"""Questions, results and account history model for the PWA (issue #204).

Stdlib-only, provider-neutral model of the ask screen: how a question
is validated before it is sent, how plan quota (issue #197) is
pre-checked, how a result is presented (answer, sources, chart data,
insufficient-data state) and how the account history is listed
(newest first, per context, searchable). The future PWA front-end
renders this state; the actual HTTP call to the API is a later issue.

Rules mirrored from the product decisions:
- Never invent an answer: without supporting data the result is an
  explicit "insufficient data" state, not a guess.
- Every answer carries its sources so the user can verify it.
- History belongs to the account and is separated by context
  (personal vs corporate, issue #199); corporate members only read.
No paid services, no secrets; question/answer contents are data the
user typed, never credentials.
"""

from __future__ import annotations

from dataclasses import dataclass, field

MAX_QUESTION_CHARS = 2000
RESULT_STATES = ("pending", "answered", "insufficient_data", "error")


@dataclass(frozen=True)
class QuestionDraft:
    """A question typed in the app, before it is sent."""

    text: str
    context: str = "personal"  # personal | corporate (issue #199)
    file_ids: tuple = ()

    def validate(self) -> list:
        errors = []
        cleaned = self.text.strip()
        if not cleaned:
            errors.append("Escreva uma pergunta.")
        elif len(cleaned) > MAX_QUESTION_CHARS:
            errors.append(
                f"Pergunta muito longa (maximo {MAX_QUESTION_CHARS} caracteres)."
            )
        if self.context not in ("personal", "corporate"):
            errors.append("Contexto invalido.")
        return errors

    def payload(self) -> dict:
        """What the app sends; trimmed text, no client-only fields."""
        return {
            "question": self.text.strip(),
            "context": self.context,
            "file_ids": list(self.file_ids),
        }


def check_question_quota(plan, questions_used_this_month: int) -> list:
    """Pre-check the monthly question cap (issue #197).

    ``plan`` is a src.accounts.plans.Plan (duck-typed:
    max_questions_per_month, None = unlimited). Empty list = may ask.
    The server remains the authority.
    """
    cap = getattr(plan, "max_questions_per_month", None)
    if cap is not None and questions_used_this_month >= cap:
        return [
            f"Limite de perguntas do plano atingido neste mes ({cap}). "
            "Faca upgrade ou aguarde o proximo mes."
        ]
    return []


@dataclass(frozen=True)
class AnswerSource:
    """One source behind an answer, so the user can verify it."""

    file_name: str
    excerpt: str = ""

    def validate(self) -> list:
        return [] if self.file_name.strip() else ["Fonte sem arquivo."]


@dataclass
class QuestionResult:
    """Result shown on the ask screen for one question."""

    question: str
    state: str = "pending"
    answer: str = ""
    sources: list = field(default_factory=list)
    chart: dict = field(default_factory=dict)  # {labels: [...], values: [...]}
    error: str = ""

    def validate(self) -> list:
        errors = []
        if self.state not in RESULT_STATES:
            errors.append("Estado de resultado invalido.")
        if self.state == "answered":
            if not self.answer.strip():
                errors.append("Resposta vazia nao pode ser exibida como resposta.")
            if not self.sources:
                errors.append("Resposta precisa mostrar as fontes.")
        if self.state == "error" and not self.error.strip():
            errors.append("Erro precisa de uma mensagem para o usuario.")
        if self.chart:
            labels = self.chart.get("labels", [])
            values = self.chart.get("values", [])
            if len(labels) != len(values):
                errors.append("Grafico com rotulos e valores desalinhados.")
        return errors

    @property
    def is_insufficient_data(self) -> bool:
        return self.state == "insufficient_data"

    def display_answer(self) -> str:
        if self.state == "insufficient_data":
            return (
                "Nao encontrei dados suficientes nos seus arquivos "
                "para responder isso com seguranca."
            )
        if self.state == "error":
            return self.error
        return self.answer


@dataclass(frozen=True)
class HistoryEntry:
    """One past question in the account history."""

    entry_id: str
    question: str
    context: str
    created_at: str  # ISO 8601, sortable as text
    state: str = "answered"

    def validate(self) -> list:
        errors = []
        if not self.entry_id.strip():
            errors.append("Entrada de historico sem id.")
        if self.context not in ("personal", "corporate"):
            errors.append("Contexto invalido.")
        if self.state not in RESULT_STATES:
            errors.append("Estado invalido.")
        return errors


def list_history(entries, context=None, search="") -> list:
    """History newest first, optionally filtered by context/search."""
    selected = [
        entry
        for entry in entries
        if (context is None or entry.context == context)
        and (not search or search.strip().lower() in entry.question.lower())
    ]
    return sorted(selected, key=lambda entry: entry.created_at, reverse=True)
