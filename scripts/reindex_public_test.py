"""Rebuild the public-test index, loading public CSVs (issues #242/#346).

Usage (lab server):
    python scripts/reindex_public_test.py \
        --documents data/public-test/processed/documents.jsonl \
        --add-csv CloudWalk=data/public-test/cloudwalk/transactional-sample.csv \
        --add-csv "Sample Superstore"=data/public-test/raw/superstore.csv

Merges deterministic CSV summaries into the document list (existing
documents win on duplicate titles), rewrites the JSONL and rebuilds
``models/vector_index.pkl`` with the configured embedding provider
(hash on the lab server). Prints a JSON summary; no secrets, no
network, no client data.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.embeddings.factory import create_embedding_generator  # noqa: E402
from src.quality.public_index import (  # noqa: E402
    build_index,
    load_documents,
    merge_csv_summaries,
    write_documents,
)


def _parse_csv_spec(spec: str) -> tuple[str, str]:
    name, separator, path = spec.partition("=")
    if not separator or not name.strip() or not path.strip():
        raise argparse.ArgumentTypeError(
            f"--add-csv expects NAME=PATH, got {spec!r}"
        )
    return name.strip(), path.strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--documents", required=True, help="documents JSONL")
    parser.add_argument(
        "--out-documents",
        default=None,
        help="merged JSONL output (default: overwrite --documents)",
    )
    parser.add_argument(
        "--index-out",
        default="models/vector_index.pkl",
        help="vector index pickle output",
    )
    parser.add_argument(
        "--add-csv",
        action="append",
        default=[],
        type=_parse_csv_spec,
        metavar="NAME=PATH",
        help="public CSV to summarize and merge (repeatable)",
    )
    args = parser.parse_args(argv)

    documents = load_documents(args.documents)
    merged, added = merge_csv_summaries(documents, args.add_csv)
    write_documents(merged, args.out_documents or args.documents)
    generator = create_embedding_generator(
        os.environ.get("LLM_EMBEDDING_PROVIDER", "hash")
    )
    result = build_index(merged, generator, args.index_out)
    print(
        json.dumps(
            {
                **result,
                "documents_before": len(documents),
                "added": added,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
