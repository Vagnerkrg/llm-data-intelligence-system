"""Build auditable summary documents from a public/test CSV dataset.

Why this exists (issue #242): the quality round measures answers over
public datasets, but a dataset only answers questions once summary
documents computed from its file are in the index. CloudWalk was absent
from the server index, so its cases scored zero regardless of retrieval.
This module computes those summaries deterministically from the CSV
itself -- totals, group deficits, freight share, chargeback rate --
so loading a dataset is a reproducible step, never hand-written numbers.
No client data belongs here; this is for public/test datasets and for
the same aggregate shapes the spreadsheet pipeline (#268) produces.
"""

import csv
from pathlib import Path


def _parse_number(value):
    if value is None:
        return None
    text = str(value).strip().replace("R$", "").replace("US$", "").replace("$", "")
    text = text.replace("%", "").strip()
    if not text or text in {"-", "--"}:
        return None
    # Accept 1,234.56 and 1.234,56 and plain 1234.56 / 1234,56.
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def _column(fieldnames, *candidates):
    lowered = {str(name).strip().lower(): name for name in fieldnames or []}
    for candidate in candidates:
        if candidate in lowered:
            return lowered[candidate]
    return None


def _fmt(value):
    return f"{value:,.2f}"


def summarize_csv(path, dataset_name):
    """Return summary documents (document + metadata) computed from a CSV."""
    path = Path(path)
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        fieldnames = reader.fieldnames or []

    def doc(title, source, body):
        return {
            "document": (
                f"Dataset público de teste: {dataset_name}\n"
                f"Fonte arquivo: {path.name}\n"
                f"Tema: {title}\n{body}\n"
                "Regra: fato calculado da planilha; insight é hipótese "
                "para validar, não causalidade provada."
            ),
            "metadata": {
                "source": source,
                "type": "public_dataset_summary",
                "dataset": dataset_name,
                "file": path.name,
                "title": title,
            },
        }

    documents = []
    sales_col = _column(fieldnames, "sales", "vendas", "revenue", "receita")
    profit_col = _column(fieldnames, "profit", "lucro")
    group_col = _column(
        fieldnames, "sub-category", "sub_category", "subcategory",
        "subcategoria", "category", "categoria",
    )
    price_col = _column(fieldnames, "price", "preço", "preco")
    freight_col = _column(fieldnames, "freight_value", "frete", "freight")
    chargeback_col = _column(
        fieldnames, "has_cbk", "chargeback", "has_chargeback", "cbk"
    )

    if sales_col and profit_col:
        sales = sum(_parse_number(r.get(sales_col)) or 0.0 for r in rows)
        profit = sum(_parse_number(r.get(profit_col)) or 0.0 for r in rows)
        margin = (profit / sales * 100) if sales else 0.0
        documents.append(doc(
            "visão geral vendas lucro prejuízo desconto", "products",
            f"Linhas {len(rows)}. Vendas US$ {_fmt(sales)}; "
            f"lucro US$ {_fmt(profit)}; margem {margin:.2f}%.",
        ))
        if group_col:
            groups = {}
            for row in rows:
                key = str(row.get(group_col, "")).strip()
                if not key or key.lower() in {"none", "nan", "null"}:
                    continue
                entry = groups.setdefault(key, {"rows": 0, "sales": 0.0, "profit": 0.0})
                entry["rows"] += 1
                entry["sales"] += _parse_number(row.get(sales_col)) or 0.0
                entry["profit"] += _parse_number(row.get(profit_col)) or 0.0
            for name, entry in sorted(groups.items()):
                documents.append(doc(
                    f"subcategoria {name} lucro prejuízo categoria produto",
                    "products",
                    f"Subcategoria {name}: {entry['rows']} linhas, vendas "
                    f"US$ {_fmt(entry['sales'])}, lucro US$ {_fmt(entry['profit'])}.",
                ))
            deficit = {k: v for k, v in groups.items() if v["profit"] < 0}
            if deficit:
                listing = "; ".join(
                    f"{name} US$ {_fmt(entry['profit'])}"
                    for name, entry in sorted(
                        deficit.items(), key=lambda item: item[1]["profit"]
                    )
                )
                documents.append(doc(
                    "subcategorias deficitárias prejuízo", "products",
                    f"Subcategorias com prejuízo: {listing}.",
                ))

    if price_col and freight_col:
        price = sum(_parse_number(r.get(price_col)) or 0.0 for r in rows)
        freight = sum(_parse_number(r.get(freight_col)) or 0.0 for r in rows)
        total = price + freight
        share = (freight / total * 100) if total else 0.0
        documents.append(doc(
            "visão geral pedidos receita frete", "orders",
            f"Itens {len(rows)}. Preço dos itens R$ {_fmt(price)}; frete "
            f"R$ {_fmt(freight)}; preço+frete R$ {_fmt(total)}; frete "
            f"equivale a {share:.2f}% de preço+frete.",
        ))
        if group_col:
            groups = {}
            for row in rows:
                key = str(row.get(group_col, "")).strip()
                if not key or key.lower() in {"none", "nan", "null"}:
                    continue
                entry = groups.setdefault(key, {"price": 0.0, "freight": 0.0})
                entry["price"] += _parse_number(row.get(price_col)) or 0.0
                entry["freight"] += _parse_number(row.get(freight_col)) or 0.0
            ranked = sorted(
                groups.items(),
                key=lambda item: (
                    item[1]["freight"] / (item[1]["price"] + item[1]["freight"])
                    if (item[1]["price"] + item[1]["freight"]) else 0.0
                ),
                reverse=True,
            )
            if ranked:
                name, entry = ranked[0]
                group_total = entry["price"] + entry["freight"]
                group_share = (
                    entry["freight"] / group_total * 100 if group_total else 0.0
                )
                documents.append(doc(
                    "frete por categoria maior participação", "orders",
                    f"Categoria com maior participação do frete: {name}, "
                    f"{group_share:.2f}% de preço+frete.",
                ))

    if chargeback_col:
        def is_chargeback(value):
            text = str(value).strip().lower()
            return text in {"1", "true", "sim", "yes", "y", "t"}

        total_rows = len(rows)
        chargebacks = sum(1 for r in rows if is_chargeback(r.get(chargeback_col)))
        rate = (chargebacks / total_rows * 100) if total_rows else 0.0
        documents.append(doc(
            "visão geral transações chargebacks taxa risco fraude", "orders",
            f"Transações {total_rows}; chargebacks {chargebacks}; "
            f"taxa de chargeback {rate:.2f}%. Sinais de risco de "
            "chargeback devem ser lidos dos agregados por usuário, "
            "comerciante e valor quando presentes no dataset; associação "
            "não é prova de fraude.",
        ))

    if not documents:
        documents.append(doc(
            "visão geral", "summary",
            f"Linhas {len(rows)}; colunas: {', '.join(fieldnames)}. "
            "Sem colunas de medida reconhecidas: insufficient_data para "
            "agregados, nenhum número inventado.",
        ))
    return documents
