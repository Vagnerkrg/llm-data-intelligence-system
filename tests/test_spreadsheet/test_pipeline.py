import unittest

from src.spreadsheet.pipeline import SpreadsheetPipeline, parse_number


class TestPipeline(unittest.TestCase):
    def dirty(self):
        return [
            {"uf": "SP", "valor": "R$ 1.234,56", "data": "01/02/2026"},
            {"uf": "São Paulo", "valor": "765,44", "data": "2026-02-02"},
            {"uf": "SP", "valor": "R$ 1.234,56", "data": "01/02/2026"},
            {"uf": "RJ", "valor": "-", "data": ""},
        ]

    def test_limpeza_tipos_duplicados_nulos(self):
        p = SpreadsheetPipeline("vendas.csv", category_map={"SP": "São Paulo"})
        rows, rep = p.process(self.dirty())
        self.assertEqual(rep.rows_read, 4)
        self.assertEqual(rep.duplicates_exact, 1)
        self.assertEqual(rep.rows_kept, 3)
        self.assertEqual(rows[0]["valor"], 1234.56)
        self.assertEqual(rows[0]["uf"], "São Paulo")
        self.assertEqual(rows[0]["data"], "2026-02-01")
        self.assertIsNone(rows[2]["valor"])
        self.assertEqual(rep.nulls_by_column["valor"], 1)
        self.assertTrue(rep.trail)
        self.assertIn("vendas.csv", rows[0]["_source"])

    def test_agregacao_com_fonte(self):
        p = SpreadsheetPipeline("vendas.csv", category_map={"SP": "São Paulo"})
        p.process(self.dirty())
        agg = p.aggregate("valor", "sum", group_by="uf")
        self.assertEqual(agg["status"], "ok")
        self.assertAlmostEqual(agg["groups"]["São Paulo"], 2000.0)

    def test_insufficient_data(self):
        p = SpreadsheetPipeline("x.csv")
        p.process([{"a": "-"}])
        self.assertEqual(p.aggregate("a")["status"], "insufficient_data")

    def test_parse_number(self):
        self.assertEqual(parse_number("1.234,56"), 1234.56)
        self.assertEqual(parse_number("10%"), 10.0)
        self.assertIsNone(parse_number("abc"))

    def test_anomalia_outlier(self):
        p = SpreadsheetPipeline("x.csv")
        p.process([{"v": str(i)} for i in [10, 11, 10.5, 12, 11.5, 10.2, 9999]])
        self.assertTrue(p.report.anomalies)


if __name__ == "__main__":
    unittest.main()
