"""Repeatable answer-quality round (issue #242).

Usage:
    python scripts/quality_round.py --answers answers.json \
        --round-id 2026-12-14-r1 [--previous report.json] [--out report.json]

``answers.json`` maps case_id -> {"answer": str, "sources": [str, ...]}.
Prints the round report as JSON. Exit codes: 0 = meets approved target
and no regression; 1 = below target / insufficient data / regression
(includes a target still pending owner approval); 2 = input error.
No provider calls and no secrets: answers are collected outside this
script (e.g. from the authenticated ask route on the lab server).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.quality.dataset import load_dataset  # noqa: E402
from src.quality.quality_gate import QualityRound, detect_regression, run_round  # noqa: E402


def _load_answers(path: str) -> dict[str, tuple[str, list[str]]]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    answers: dict[str, tuple[str, list[str]]] = {}
    for case_id, item in raw.items():
        if not isinstance(item, dict) or "answer" not in item:
            raise ValueError(f"answers[{case_id!r}] must be {{'answer': ..., 'sources': [...]}}")
        answers[case_id] = (str(item["answer"]), [str(s) for s in item.get("sources", [])])
    return answers


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--answers", required=True, help="answers JSON file")
    parser.add_argument("--round-id", required=True, help="round identifier, e.g. 2026-12-14-r1")
    parser.add_argument("--dataset", default=None, help="dataset JSON (default: registered official v2)")
    parser.add_argument("--previous", default=None, help="previous round report JSON")
    parser.add_argument("--out", default=None, help="also write the report to this file")
    args = parser.parse_args(argv)

    try:
        dataset = load_dataset(args.dataset)
        answers = _load_answers(args.answers)
        unknown = sorted(set(answers) - {c.case_id for c in dataset.cases})
        if unknown:
            raise ValueError(f"unknown case_id(s) for {dataset.version}: {unknown}")
        round_ = run_round(
            args.round_id, dataset.version, dataset.cases, answers, target=dataset.target
        )
        report = dict(round_.report)
        report["target_status"] = dataset.target_status
        report["coverage"] = f"{round_.samples}/{len(dataset.cases)}"
        if args.previous:
            previous_raw = json.loads(Path(args.previous).read_text(encoding="utf-8"))
            previous = QualityRound(
                str(previous_raw.get("round_id", "previous")),
                str(previous_raw.get("dataset_version", "")),
                previous_raw,
            )
            report["regression"] = detect_regression(previous, round_)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2

    text = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True)
    print(text)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    if report["verdict"] != "meets_target":
        return 1
    if report.get("regression", {}).get("verdict") == "regression":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
