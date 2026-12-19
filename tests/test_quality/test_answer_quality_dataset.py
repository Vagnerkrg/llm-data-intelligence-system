"""Tests for the versioned answer-quality dataset (issue #242).

Golden answers below are fixtures built from the registered expected
facts -- they prove the metric/dataset wiring, they are NOT a measured
quality round. A real round collects answers from the product and runs
scripts/quality_round.py; quality is only declared from that report.
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import quality_round  # noqa: E402
from src.quality.dataset import load_dataset  # noqa: E402
from src.quality.quality_gate import QualityTarget, detect_regression, run_round  # noqa: E402

GOLDEN = {
    "cloudwalk-total": ("3.199 transações CNP e 391 chargebacks.", ["cloudwalk.csv"]),
    "cloudwalk-rate": ("Taxa de chargeback de 12,22%.", ["cloudwalk.csv"]),
    "cloudwalk-risk": ("Sinais de risco de chargeback e fraude.", ["cloudwalk.csv"]),
    "superstore-totals": (
        "Vendas US$ 2.297.200,86, lucro US$ 286.397,02, margem 12,47%.",
        ["superstore.csv"],
    ),
    "superstore-discount": (
        "1.393 linhas com desconto >= 30% somaram prejuízo de US$ 135.376,06.",
        ["superstore.csv"],
    ),
    "superstore-deficit": (
        "Tables (-US$ 17.725,48) e Bookcases deram prejuízo.",
        ["superstore.csv"],
    ),
    "olist-late": ("96.478 entregues, 7.826 atrasados (8,11%).", ["olist_orders.csv"]),
    "olist-rating": ("Atrasados: 2,567. No prazo: 4,294.", ["olist_reviews.csv"]),
    "olist-freight": (
        "Frete é 14,21% de preço+frete; eletronicos chega a 22,52%.",
        ["olist_items.csv"],
    ),
    "uci-cancellations": (
        "3.836 faturas canceladas; linhas negativas somam -£ 896.812,49.",
        ["Online Retail.xlsx"],
    ),
    "uci-missing-customer": (
        "135.080 linhas sem CustomerID (24,93%).",
        ["Online Retail.xlsx"],
    ),
    # Holdout cases promoted to official in v2 (2026-12-19).
    "holdout-superstore-west": ("Vendas US$ 725.457,82, lucro US$ 108.418,45, margem 14,94%.", ["superstore.csv"]),
    "holdout-superstore-furniture": ("Vendas US$ 741.999,80, lucro US$ 18.451,27, margem 2,49%.", ["superstore.csv"]),
    "holdout-superstore-copiers": ("68 linhas, vendas US$ 149.528,03, lucro US$ 55.617,82.", ["superstore.csv"]),
    "holdout-superstore-discount-low": ("4.944 linhas, lucro US$ 331.435,77.", ["superstore.csv"]),
    "holdout-olist-ma": ("740 pedidos, frete 20,85%.", ["olist_items.csv"]),
    "holdout-olist-moveis-sala": ("503 itens, frete 20,68%.", ["olist_items.csv"]),
    "holdout-olist-credit-card": ("76.795 pagamentos, R$ 12.542.084,19, média 3,51 parcelas.", ["olist_payments.csv"]),
    "holdout-olist-orders-canceled": ("99.441 pedidos, 625 cancelados.", ["olist_orders.csv"]),
    "holdout-uci-netherlands": ("2.359 linhas, £ 285.446,34.", ["Online Retail.xlsx"]),
    "holdout-uci-regency": ("13.879 unidades, £ 174.484,74.", ["Online Retail.xlsx"]),
    "holdout-cloudwalk-non-chargeback": ("2.808 sem chargeback, 87,78%.", ["cloudwalk.csv"]),
}


def test_dataset_loads_versioned_with_provenance():
    ds = load_dataset()
    assert ds.version == "answer-quality-v2"
    assert len(ds.cases) == 22
    assert len({c.case_id for c in ds.cases}) == 22
    # v1 tuning cases and promoted holdout cases are all present.
    ids = {c.case_id for c in ds.cases}
    assert "superstore-totals" in ids and "holdout-olist-credit-card" in ids
    assert all(c.facts and c.requires_sources for c in ds.cases)
    # Provenance/license recorded per source dataset.
    assert ds.sources["uci_online_retail"]["license"] == "CC BY 4.0"
    assert ds.sources["olist"]["license"] == "CC BY-NC-SA 4.0"
    assert ds.sources["superstore"]["sha256"]
    assert ds.metric["name"] == "mean_case_score"


def test_registered_target_is_approved_by_owner():
    ds = load_dataset()
    assert ds.target.minimum == 0.8
    assert ds.target.approved_by_owner is True
    assert ds.target_status == "approved"


def test_golden_answers_score_full_with_approved_target():
    ds = load_dataset()
    round_ = run_round("fixture", ds.version, ds.cases, GOLDEN, target=ds.target)
    assert round_.samples == 22
    assert round_.mean_score == 1.0
    assert round_.report["verdict"] == "meets_target"


def test_approved_target_meets_and_metric_is_repeatable():
    ds = load_dataset()
    approved = QualityTarget(ds.target.minimum, approved_by_owner=True)
    first = run_round("r1", ds.version, ds.cases, GOLDEN, target=approved)
    second = run_round("r1", ds.version, ds.cases, GOLDEN, target=approved)
    assert first.report == second.report
    assert first.report["verdict"] == "meets_target"


def test_regression_detectable_between_rounds():
    ds = load_dataset()
    approved = QualityTarget(ds.target.minimum, approved_by_owner=True)
    good = run_round("r1", ds.version, ds.cases, GOLDEN, target=approved)
    degraded = dict(GOLDEN)
    degraded["olist-rating"] = ("Não sei.", [])
    degraded["superstore-totals"] = ("Vendas altas.", ["superstore.csv"])
    bad = run_round("r2", ds.version, ds.cases, degraded, target=approved)
    out = detect_regression(good, bad)
    assert out["verdict"] == "regression" and out["delta"] < 0


def test_answers_without_sources_are_penalized_in_dataset_cases():
    ds = load_dataset()
    no_sources = {k: (v[0], []) for k, v in GOLDEN.items()}
    approved = QualityTarget(0.8, approved_by_owner=True)
    round_ = run_round("r1", ds.version, ds.cases, no_sources, target=approved)
    assert round_.mean_score == 0.5
    assert round_.report["verdict"] == "below_target"


def _write_dataset(tmp_path, mutate):
    raw = json.loads(
        (Path(__file__).resolve().parents[2] / "data/quality/answer_quality_v2.json")
        .read_text(encoding="utf-8")
    )
    mutate(raw)
    path = tmp_path / "dataset.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    return path


def test_dataset_validation_rejects_duplicates_and_bad_regex(tmp_path):
    dup = _write_dataset(tmp_path, lambda r: r["cases"].append(dict(r["cases"][0])))
    with pytest.raises(ValueError, match="duplicate"):
        load_dataset(dup)
    bad = _write_dataset(
        tmp_path, lambda r: r["cases"][0]["facts"][0].update(patterns=["("])
    )
    with pytest.raises(Exception):
        load_dataset(bad)


def test_dataset_validation_rejects_undeclared_source_and_bad_target(tmp_path):
    undeclared = _write_dataset(
        tmp_path, lambda r: r["cases"][0].update(dataset="desconhecido")
    )
    with pytest.raises(ValueError, match="not declared"):
        load_dataset(undeclared)
    bad_target = _write_dataset(
        tmp_path, lambda r: r["registered_target"].update(minimum=1.5)
    )
    with pytest.raises(ValueError):
        load_dataset(bad_target)


def test_runner_reports_and_exit_codes(tmp_path, capsys):
    answers = tmp_path / "answers.json"
    answers.write_text(
        json.dumps(
            {k: {"answer": v[0], "sources": v[1]} for k, v in GOLDEN.items()}
        ),
        encoding="utf-8",
    )
    out = tmp_path / "report.json"
    # Approved target + perfect fixture -> exit 0, report written.
    code = quality_round.main(
        ["--answers", str(answers), "--round-id", "fixture-r1", "--out", str(out)]
    )
    assert code == 0
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["dataset_version"] == "answer-quality-v2"
    assert report["coverage"] == "22/22"
    assert report["mean_score"] == 1.0
    assert report["target_status"] == "approved"
    capsys.readouterr()


def test_runner_rejects_unknown_case_and_empty_answers(tmp_path, capsys):
    answers = tmp_path / "answers.json"
    answers.write_text(json.dumps({"nope": {"answer": "x", "sources": []}}), encoding="utf-8")
    assert quality_round.main(["--answers", str(answers), "--round-id", "r"]) == 2
    answers.write_text("{}", encoding="utf-8")
    assert quality_round.main(["--answers", str(answers), "--round-id", "r"]) == 1
    printed = capsys.readouterr().out
    assert "insufficient_data" in printed
