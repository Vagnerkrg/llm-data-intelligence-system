"""Rebuild the public-test vector index reproducibly (issues #242/#346).

The lab server index (49 documents) was built by hand: no script in
the repo could regenerate ``models/vector_index.pkl`` from
``documents.jsonl``, and CloudWalk was never loaded, so its quality
cases scored zero regardless of retrieval. This module is the
reproducible step: load the existing summary documents, merge in
deterministic summaries computed from public CSVs
(:func:`summarize_csv` -- numbers come from the file, never typed by
hand), deduplicate by summary title, embed and save the index.

Public/test datasets only; no client data belongs here.
"""

import json
import re
import unicodedata
from pathlib import Path

from src.index.vector_index import VectorIndex
from src.quality.public_dataset_summary import summarize_csv


def _normalize(text):
    text = unicodedata.normalize("NFKD", str(text).lower())
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def _dedupe_key(document):
    metadata = document.get("metadata") or {}
    title = _normalize(metadata.get("title", "")).strip()
    if title:
        return ("title", _normalize(metadata.get("source", "")), title)
    return ("text", re.sub(r"\s+", " ", document.get("text", ""))[:200])


def load_documents(path):
    """Load ``{text, metadata}`` JSONL summary documents."""
    documents = []
    with Path(path).open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            text = item.get("text") or item.get("document") or ""
            if not text:
                raise ValueError(f"document without text in {path}")
            documents.append(
                {"text": text, "metadata": item.get("metadata") or {}}
            )
    return documents


def merge_csv_summaries(documents, csv_specs):
    """Merge summaries computed from ``(dataset_name, csv_path)`` pairs.

    Existing documents win on duplicate summary titles, so a richer
    hand-checked overview is never replaced by the generated one;
    genuinely new summaries (a dataset that was absent, the deficit
    listing) are appended. Returns ``(merged, added_titles)``.
    """
    merged = list(documents)
    seen = {_dedupe_key(document) for document in merged}
    added = []
    for dataset_name, csv_path in csv_specs:
        for summary in summarize_csv(csv_path, dataset_name):
            document = {
                "text": summary["document"],
                "metadata": summary["metadata"],
            }
            key = _dedupe_key(document)
            if key in seen:
                continue
            seen.add(key)
            merged.append(document)
            added.append(
                f"{dataset_name}: {document['metadata'].get('title', '')}"
            )
    return merged, added


def write_documents(documents, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for document in documents:
            handle.write(json.dumps(document, ensure_ascii=False) + "\n")


def build_index(documents, embedding_generator, index_path):
    """Embed every document and save a fresh VectorIndex pickle."""
    index = VectorIndex(str(index_path))
    texts = [document["text"] for document in documents]
    metadata = [document["metadata"] for document in documents]
    index.add(embedding_generator.generate(texts), texts, metadata)
    index.save()
    return {"documents": len(texts), "index_path": str(index_path)}
