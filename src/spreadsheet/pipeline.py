"""Pipeline de tratamento de planilhas (issue #268).

Transforma linhas brutas em base confiavel: perfilamento, limpeza,
tipos, duplicados, nulos, agregacoes, anomalias e relatorio de
qualidade, sempre com fonte rastreavel e sem inventar numero.
Arquivo original nunca e alterado; transformacoes ficam na trilha.
"""
from __future__ import annotations

import re
import statistics
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

NULL_TOKENS = {"", "-", "--", "null", "none", "nan", "n/a"}


def _norm_text(v):
    s = unicodedata.normalize("NFKD", str(v).strip())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).casefold()


def parse_number(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    s = str(v).strip().replace("R$", "").replace("%", "").strip()
    if not s:
        return None
    if "," in s and "." in s:  # 1.234,56
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:  # 1234,56
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def parse_date(v):
    s = str(v).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


@dataclass
class QualityReport:
    source: str
    rows_read: int = 0
    rows_kept: int = 0
    duplicates_exact: int = 0
    nulls_by_column: dict = field(default_factory=dict)
    conversions_failed: dict = field(default_factory=dict)
    anomalies: list = field(default_factory=list)
    trail: list = field(default_factory=list)

    def as_dict(self):
        return {**self.__dict__}


class SpreadsheetPipeline:
    def __init__(self, source="planilha", category_map=None):
        self.source = source
        self.category_map = {_norm_text(k): v for k, v in (category_map or {}).items()}
        self.report = QualityReport(source=source)
        self.rows = []

    def process(self, raw_rows):
        self.report.rows_read = len(raw_rows)
        seen = set()
        for i, raw in enumerate(raw_rows):
            row = {}
            for col, val in raw.items():
                if val is None or _norm_text(val) in NULL_TOKENS:
                    row[col] = None
                    self.report.nulls_by_column[col] = self.report.nulls_by_column.get(col, 0) + 1
                    continue
                num = parse_number(val)
                date = parse_date(val) if num is None else None
                if num is not None:
                    row[col] = num
                    if str(val).strip() != str(num):
                        self.report.trail.append({"row": i, "col": col, "from": str(val), "to": num, "rule": "number"})
                elif date is not None:
                    row[col] = date
                    self.report.trail.append({"row": i, "col": col, "from": str(val), "to": date, "rule": "date"})
                else:
                    text = re.sub(r"\s+", " ", str(val).strip())
                    canon = self.category_map.get(_norm_text(text))
                    if canon and canon != text:
                        self.report.trail.append({"row": i, "col": col, "from": text, "to": canon, "rule": "category_map"})
                        text = canon
                    row[col] = text
            key = tuple(sorted((k, str(v)) for k, v in row.items()))
            if key in seen:
                self.report.duplicates_exact += 1
                self.report.trail.append({"row": i, "rule": "duplicate_exact_removed"})
                continue
            seen.add(key)
            row["_source"] = f"{self.source}:linha {i + 2}"
            self.rows.append(row)
        self.report.rows_kept = len(self.rows)
        self._anomalies()
        return self.rows, self.report

    def _anomalies(self):
        cols = {}
        for r in self.rows:
            for k, v in r.items():
                if isinstance(v, (int, float)):
                    cols.setdefault(k, []).append(v)
        for col, vals in cols.items():
            if len(vals) < 4:
                continue
            q1, _, q3 = statistics.quantiles(vals, n=4)
            iqr = q3 - q1
            for v in vals:
                if iqr and (v < q1 - 1.5 * iqr or v > q3 + 1.5 * iqr):
                    self.report.anomalies.append({"col": col, "value": v, "rule": "iqr_outlier"})

    def aggregate(self, column, op="sum", group_by=None):
        vals = [r[column] for r in self.rows if isinstance(r.get(column), (int, float))]
        if not vals:
            return {"status": "insufficient_data", "source": self.source}
        fn = {"sum": sum, "mean": statistics.mean, "median": statistics.median,
              "min": min, "max": max, "count": len}[op]
        if group_by:
            groups = {}
            for r in self.rows:
                if isinstance(r.get(column), (int, float)):
                    groups.setdefault(r.get(group_by), []).append(r[column])
            return {"status": "ok", "source": self.source,
                    "groups": {str(k): fn(v) for k, v in groups.items()}}
        return {"status": "ok", "value": fn(vals), "n": len(vals), "source": self.source}
