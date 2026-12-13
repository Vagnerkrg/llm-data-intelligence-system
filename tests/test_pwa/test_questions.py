"""Tests for the PWA questions/results/history model (issue #204)."""

from src.accounts.plans import DEFAULT_PLANS
from src.pwa.questions import (
    MAX_QUESTION_CHARS,
    AnswerSource,
    HistoryEntry,
    QuestionDraft,
    QuestionResult,
    check_question_quota,
    list_history,
)


def test_valid_question_payload_trims_text():
    draft = QuestionDraft("  Quais produtos mais venderam?  ", file_ids=("f1",))
    assert draft.validate() == []
    assert draft.payload() == {
        "question": "Quais produtos mais venderam?",
        "context": "personal",
        "file_ids": ["f1"],
    }


def test_empty_question_rejected():
    assert QuestionDraft("   ").validate()


def test_too_long_question_rejected():
    assert QuestionDraft("a" * (MAX_QUESTION_CHARS + 1)).validate()


def test_invalid_context_rejected():
    assert QuestionDraft("Pergunta?", context="outro").validate()


def test_quota_precheck_blocks_at_cap():
    plan = DEFAULT_PLANS["basic"]
    cap = plan.max_questions_per_month
    assert check_question_quota(plan, cap - 1) == []
    assert check_question_quota(plan, cap)


def test_quota_unlimited_plan_never_blocks():
    class Unlimited:
        max_questions_per_month = None

    assert check_question_quota(Unlimited(), 10**9) == []


def test_answered_result_requires_answer_and_sources():
    assert QuestionResult("Q?", state="answered", answer="A.").validate()
    ok = QuestionResult(
        "Q?",
        state="answered",
        answer="Produto A liderou.",
        sources=[AnswerSource("vendas.csv")],
    )
    assert ok.validate() == []
    assert ok.display_answer() == "Produto A liderou."


def test_insufficient_data_never_invents_answer():
    result = QuestionResult("Q?", state="insufficient_data")
    assert result.is_insufficient_data
    assert "dados suficientes" in result.display_answer()


def test_error_result_requires_message():
    assert QuestionResult("Q?", state="error").validate()
    result = QuestionResult("Q?", state="error", error="Tente de novo.")
    assert result.validate() == []
    assert result.display_answer() == "Tente de novo."


def test_chart_labels_and_values_must_align():
    bad = QuestionResult(
        "Q?",
        state="answered",
        answer="A.",
        sources=[AnswerSource("vendas.csv")],
        chart={"labels": ["A", "B"], "values": [1]},
    )
    assert bad.validate()
    good = QuestionResult(
        "Q?",
        state="answered",
        answer="A.",
        sources=[AnswerSource("vendas.csv")],
        chart={"labels": ["A", "B"], "values": [92, 64]},
    )
    assert good.validate() == []


def _entries():
    return [
        HistoryEntry("1", "Vendas de janeiro?", "personal", "2026-12-01T10:00:00"),
        HistoryEntry("2", "Chargebacks da empresa?", "corporate", "2026-12-03T10:00:00"),
        HistoryEntry("3", "Clientes em risco?", "personal", "2026-12-02T10:00:00"),
    ]


def test_history_newest_first_and_context_filter():
    assert [e.entry_id for e in list_history(_entries())] == ["2", "3", "1"]
    personal = list_history(_entries(), context="personal")
    assert [e.entry_id for e in personal] == ["3", "1"]


def test_history_search_is_case_insensitive():
    found = list_history(_entries(), search="CHARGEBACK")
    assert [e.entry_id for e in found] == ["2"]
    assert HistoryEntry("9", "Q?", "personal", "2026-12-01").validate() == []
