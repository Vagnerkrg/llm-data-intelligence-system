"""Issue #242: deterministic summary documents from a public CSV."""

from src.quality.public_dataset_summary import summarize_csv


def _write(tmp_path, name, content):
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return path


def test_sales_profit_overview_and_deficit_groups(tmp_path):
    path = _write(tmp_path, "store.csv",
                  "Sub-Category,Sales,Profit\n"
                  "Tables,100.00,-30.00\n"
                  "Bookcases,50.00,-10.00\n"
                  "Chairs,200.00,40.00\n")
    docs = summarize_csv(path, "Sample Store")
    text = "\n".join(d["document"] for d in docs)
    assert "Vendas US$ 350.00" in text
    assert "lucro US$ 0.00" in text
    assert "Subcategorias com prejuízo: Tables US$ -30.00; Bookcases US$ -10.00" in text
    assert all(d["metadata"]["dataset"] == "Sample Store" for d in docs)


def test_freight_share_overall_and_top_category(tmp_path):
    path = _write(tmp_path, "items.csv",
                  "category,price,freight_value\n"
                  "eletronicos,80.00,20.00\n"
                  "livros,90.00,10.00\n")
    docs = summarize_csv(path, "Loja")
    text = "\n".join(d["document"] for d in docs)
    assert "frete equivale a 15.00% de preço+frete" in text
    assert "eletronicos, 20.00%" in text


def test_chargeback_count_and_rate(tmp_path):
    rows = "\n".join("1" if i < 3 else "0" for i in range(10))
    path = _write(tmp_path, "tx.csv", f"has_cbk\n{rows}\n")
    docs = summarize_csv(path, "CloudWalk case")
    text = "\n".join(d["document"] for d in docs)
    assert "Transações 10; chargebacks 3; taxa de chargeback 30.00%" in text


def test_unknown_measures_are_insufficient_data(tmp_path):
    path = _write(tmp_path, "x.csv", "nome,cidade\nAna,SP\n")
    docs = summarize_csv(path, "X")
    assert "insufficient_data" in docs[0]["document"]
