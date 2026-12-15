import pytest

from src.quality.answer_evaluation import (
    CLOUDWALK_CASES,
    evaluate_case,
    evaluate_run,
    server_run_gate,
)


def test_cloudwalk_cases_are_checkable():
    assert len(CLOUDWALK_CASES) == 3
    assert all(c.facts for c in CLOUDWALK_CASES)


def test_correct_answer_with_sources_scores_full():
    case = CLOUDWALK_CASES[0]
    r = evaluate_case(case, "Sao 3.199 transacoes e 391 chargebacks.", ["dataset.csv"])
    assert r.score == 1.0 and r.missing == []


def test_missing_fact_is_reported():
    case = CLOUDWALK_CASES[1]
    r = evaluate_case(case, "A taxa e alta.", ["dataset.csv"])
    assert r.score == 0.0 and r.missing == ["12.22%"]


def test_answer_without_sources_is_penalized():
    case = CLOUDWALK_CASES[1]
    r = evaluate_case(case, "Taxa de 12,22%.", [])
    assert r.score == 0.5 and not r.has_sources


def test_empty_answer_scores_zero():
    r = evaluate_case(CLOUDWALK_CASES[0], "", [])
    assert r.score == 0.0 and len(r.missing) == 2


def test_run_without_samples_is_insufficient_data():
    out = evaluate_run(CLOUDWALK_CASES, {}, target=0.8)
    assert out["verdict"] == "insufficient_data" and out["mean_score"] is None


def test_run_meets_target():
    answers = {
        "cloudwalk-total": ("3.199 transacoes, 391 chargebacks", ["d.csv"]),
        "cloudwalk-rate": ("12.22%", ["d.csv"]),
        "cloudwalk-risk": ("risco de chargeback", ["d.csv"]),
    }
    out = evaluate_run(CLOUDWALK_CASES, answers, target=0.8)
    assert out["verdict"] == "meets_target" and out["mean_score"] == 1.0


def test_run_below_target():
    answers = {"cloudwalk-rate": ("nao sei", [])}
    out = evaluate_run(CLOUDWALK_CASES, answers, target=0.8)
    assert out["verdict"] == "below_target" and out["samples"] == 1


def test_target_must_be_valid():
    with pytest.raises(ValueError):
        evaluate_run(CLOUDWALK_CASES, {}, target=1.5)


def test_server_gate_requires_dataset_and_secret_names():
    gate = server_run_gate(dataset_loaded=False, secret_names_present={"GROQ_API_KEY"})
    assert not gate["ready"] and gate["missing_secret_names"] == ["LLM_API_KEY"]


def test_server_gate_ready():
    gate = server_run_gate(
        dataset_loaded=True,
        secret_names_present={"GROQ_API_KEY", "LLM_API_KEY"},
    )
    assert gate["ready"] and gate["missing_secret_names"] == []


def test_evaluation_is_repeatable():
    answers = {"cloudwalk-rate": ("12,22%", ["d.csv"])}
    assert evaluate_run(CLOUDWALK_CASES, answers, target=0.5) == evaluate_run(
        CLOUDWALK_CASES, answers, target=0.5
    )


def test_thin_space_thousands_separator_matches_fact():
    # Issue #242 round 2026-12-15: the LLM wrote "1\u2009393 linhas" /
    # "135\u2009376,06" (thin space) and a correct answer scored 0.
    from src.quality.answer_evaluation import EvalCase, ExpectedFact

    case = EvalCase(
        "superstore-discount",
        "Qual o resultado das linhas com desconto de 30% ou mais?",
        (
            ExpectedFact("1.393 linhas", (r"1[.,]393",)),
            ExpectedFact("prejuizo 135.376", (r"135[.,]376",)),
        ),
    )
    answer = "Totalizam 1\u2009393 linhas, lucro de US$ \u2212135\u2009376,06."
    r = evaluate_case(case, answer, ["superstore.csv"])
    assert r.score == 1.0 and r.missing == []
