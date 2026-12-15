"""Repeatable answer-quality evaluation (issue #216).

First real-data test uses a known public dataset with checkable answers
(CloudWalk chargeback case: 3,199 CNP transactions, 391 chargebacks,
12.22% chargeback rate -- numbers verified in the portfolio case study).
The harness is provider-neutral and stdlib-only: it scores answers
against expected facts, requires sources, and never invents a quality
number -- without evaluated samples the verdict is insufficient_data.
Secrets are referenced by name only (GROQ_API_KEY / LLM_API_KEY).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

REQUIRED_SECRET_NAMES = ("GROQ_API_KEY", "LLM_API_KEY")
VERDICTS = ("insufficient_data", "below_target", "meets_target")


@dataclass(frozen=True)
class ExpectedFact:
    label: str
    patterns: tuple[str, ...]  # any pattern (regex, case-insensitive) matches


@dataclass(frozen=True)
class EvalCase:
    case_id: str
    question: str
    facts: tuple[ExpectedFact, ...]
    requires_sources: bool = True


@dataclass
class CaseResult:
    case_id: str
    facts_found: int
    facts_total: int
    has_sources: bool
    missing: list[str] = field(default_factory=list)

    @property
    def score(self) -> float:
        if self.facts_total == 0:
            return 0.0
        base = self.facts_found / self.facts_total
        return base if self.has_sources else base / 2


# Known public dataset, checkable answers (CloudWalk case study).
CLOUDWALK_CASES = (
    EvalCase(
        "cloudwalk-total",
        "Quantas transacoes CNP e quantos chargebacks ha no dataset?",
        (
            ExpectedFact("3199 transacoes", (r"3[.,]?199",)),
            ExpectedFact("391 chargebacks", (r"\b391\b",)),
        ),
    ),
    EvalCase(
        "cloudwalk-rate",
        "Qual a taxa de chargeback do dataset?",
        (ExpectedFact("12.22%", (r"12[.,]22\s*%",)),),
    ),
    EvalCase(
        "cloudwalk-risk",
        "Quais sinais indicam risco de chargeback?",
        (
            ExpectedFact(
                "sinal de risco",
                (r"risco|chargeback|fraude|disputa",),
            ),
        ),
    ),
)


_THOUSANDS_SPACE = re.compile(r"(?<=\d)[\u00a0\u2000-\u200a\u202f ](?=\d)")


def normalize_answer(answer: str) -> str:
    """Canonicalise thousands separators before fact matching.

    LLMs commonly write pt-BR thousands with a thin/no-break space
    ("1\u2009393 linhas", "US$ 135\u2009376,06"). Removing that space
    ("1393") breaks patterns that expect a separator ("1[.,]393") and
    scored a correct answer as 0 in the 2026-12-15 round (issue #242).
    Replacing digit-space-digit with "." keeps the grouping visible.
    """
    return _THOUSANDS_SPACE.sub(".", answer or "")


def evaluate_case(case: EvalCase, answer: str, sources: list[str]) -> CaseResult:
    missing = []
    found = 0
    normalized = normalize_answer(answer)
    for fact in case.facts:
        if any(re.search(p, normalized, re.IGNORECASE) for p in fact.patterns):
            found += 1
        else:
            missing.append(fact.label)
    has_sources = bool(sources) if case.requires_sources else True
    return CaseResult(case.case_id, found, len(case.facts), has_sources, missing)


def evaluate_run(
    cases: tuple[EvalCase, ...],
    answers: dict[str, tuple[str, list[str]]],
    *,
    target: float,
) -> dict:
    """Score a run; target is explicit configuration, never invented."""
    if not 0.0 <= target <= 1.0:
        raise ValueError("target must be between 0 and 1")
    results = [
        evaluate_case(c, *answers[c.case_id]) for c in cases if c.case_id in answers
    ]
    if not results:
        return {"verdict": "insufficient_data", "samples": 0, "mean_score": None}
    mean = sum(r.score for r in results) / len(results)
    verdict = "meets_target" if mean >= target else "below_target"
    return {
        "verdict": verdict,
        "samples": len(results),
        "mean_score": round(mean, 4),
        "target": target,
        "cases": [
            {"case_id": r.case_id, "score": round(r.score, 4), "missing": r.missing}
            for r in results
        ],
    }


def server_run_gate(*, dataset_loaded: bool, secret_names_present: set[str]) -> dict:
    """Gate for the lab-server run: dataset + secrets by name, no values."""
    missing = [n for n in REQUIRED_SECRET_NAMES if n not in secret_names_present]
    ready = dataset_loaded and not missing
    return {
        "ready": ready,
        "dataset_loaded": dataset_loaded,
        "missing_secret_names": missing,
    }
