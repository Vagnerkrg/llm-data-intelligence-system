"""Reproducible public-test reindex (issues #242/#346).

CloudWalk was absent from the lab index and no script could rebuild
it; merging CSV summaries must add the missing dataset without
replacing richer existing overviews.
"""

import json

from src.embeddings.hash_embedding import HashEmbeddingGenerator
from src.index.vector_index import VectorIndex
from src.quality.public_index import (
    build_index,
    load_documents,
    merge_csv_summaries,
    write_documents,
)


def _existing():
    return [
        {
            "text": "Superstore overview with totals",
            "metadata": {
                "dataset": "Sample Superstore (ensino)",
                "source": "products",
                "title": "visão geral vendas lucro prejuízo desconto",
            },
        }
    ]


def _chargeback_csv(tmp_path):
    path = tmp_path / "transactions.csv"
    path.write_text(
        "transaction_id,has_cbk\n1,TRUE\n2,FALSE\n3,FALSE\n4,FALSE\n",
        encoding="utf-8",
    )
    return path


def test_merge_adds_absent_dataset_from_csv(tmp_path):
    merged, added = merge_csv_summaries(
        _existing(), [("CloudWalk", _chargeback_csv(tmp_path))]
    )
    assert len(merged) == 2
    assert added and added[0].startswith("CloudWalk:")
    cloudwalk = merged[1]
    assert cloudwalk["metadata"]["dataset"] == "CloudWalk"
    assert "Transações 4" in cloudwalk["text"]
    assert "chargebacks 1" in cloudwalk["text"]
    assert "25.00%" in cloudwalk["text"]


def test_merge_keeps_existing_overview_on_duplicate_title(tmp_path):
    sales = tmp_path / "sales.csv"
    sales.write_text(
        "Sub-Category,Sales,Profit\nTables,10,-5\nChairs,20,8\n",
        encoding="utf-8",
    )
    merged, added = merge_csv_summaries(
        _existing(), [("Sample Superstore", sales)]
    )
    overviews = [
        item for item in merged
        if item["metadata"]["title"].startswith("visão geral")
    ]
    assert len(overviews) == 1
    assert overviews[0]["text"] == "Superstore overview with totals"
    # The deficit listing is new and must be added.
    assert any("deficitárias" in title for title in added)
    deficit = [
        item for item in merged
        if "deficit" in item["metadata"]["title"]
    ]
    assert deficit and "Tables" in deficit[0]["text"]


def test_documents_roundtrip_and_index_build(tmp_path):
    documents_path = tmp_path / "documents.jsonl"
    write_documents(_existing(), documents_path)
    loaded = load_documents(documents_path)
    assert loaded == _existing()

    index_path = tmp_path / "models" / "vector_index.pkl"
    result = build_index(loaded, HashEmbeddingGenerator(), index_path)
    assert result["documents"] == 1
    index = VectorIndex(str(index_path))
    index.load()
    assert index.documents == ["Superstore overview with totals"]
    assert json.loads(documents_path.read_text(encoding="utf-8")) == loaded[0]
