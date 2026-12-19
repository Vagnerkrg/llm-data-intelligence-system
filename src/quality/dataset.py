"""Versioned answer-quality dataset (issue #242).

Loads the registered question/expected-answer set
(``data/quality/answer_quality_v2.json``): public, checkable datasets
plus business cases, the repeatable metric definition, and the
registered minimum target. The official set is v2 (22 cases: the 11 v1 tuning cases plus the
11 holdout cases frozen on 2026-12-19 and promoted to official by
the owner that day; target unchanged at 0.80, no case removed). Stdlib-only and provider-neutral.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from src.quality.answer_evaluation import EvalCase, ExpectedFact
from src.quality.quality_gate import QualityTarget

DEFAULT_DATASET_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "quality" / "answer_quality_v2.json"
)


@dataclass(frozen=True)
class QualityDataset:
    version: str
    target: QualityTarget
    target_status: str
    cases: tuple[EvalCase, ...]
    sources: dict
    metric: dict


def _parse_cases(raw_cases: list, sources: dict) -> tuple[EvalCase, ...]:
    if not raw_cases:
        raise ValueError("dataset must contain at least one case")
    seen: set[str] = set()
    cases = []
    for raw in raw_cases:
        case_id = str(raw.get("case_id", "")).strip()
        if not case_id:
            raise ValueError("case without case_id")
        if case_id in seen:
            raise ValueError(f"duplicate case_id: {case_id}")
        seen.add(case_id)
        if raw.get("dataset") not in sources:
            raise ValueError(f"case {case_id}: dataset not declared in sources")
        if not str(raw.get("question", "")).strip():
            raise ValueError(f"case {case_id}: empty question")
        facts = []
        for raw_fact in raw.get("facts", []):
            patterns = tuple(raw_fact.get("patterns", ()))
            if not patterns:
                raise ValueError(f"case {case_id}: fact without patterns")
            for pattern in patterns:
                re.compile(pattern)  # invalid regex fails the load, loudly
            facts.append(ExpectedFact(str(raw_fact["label"]), patterns))
        if not facts:
            raise ValueError(f"case {case_id}: no expected facts")
        cases.append(
            EvalCase(
                case_id=case_id,
                question=str(raw["question"]),
                facts=tuple(facts),
                requires_sources=bool(raw.get("requires_sources", True)),
            )
        )
    return tuple(cases)


def load_dataset(path: Path | str | None = None) -> QualityDataset:
    """Load and validate the versioned dataset; errors are explicit."""
    dataset_path = Path(path) if path is not None else DEFAULT_DATASET_PATH
    raw = json.loads(dataset_path.read_text(encoding="utf-8"))
    version = str(raw.get("dataset_version", "")).strip()
    if not version:
        raise ValueError("dataset_version is required")
    sources = raw.get("sources") or {}
    if not sources:
        raise ValueError("sources metadata is required (provenance/license)")
    registered = raw.get("registered_target") or {}
    if "minimum" not in registered:
        raise ValueError("registered_target.minimum is required")
    target = QualityTarget(
        float(registered["minimum"]),
        approved_by_owner=bool(registered.get("approved_by_owner", False)),
    )
    return QualityDataset(
        version=version,
        target=target,
        target_status=str(registered.get("status", "pending_owner_approval")),
        cases=_parse_cases(raw.get("cases") or [], sources),
        sources=sources,
        metric=raw.get("metric") or {},
    )
