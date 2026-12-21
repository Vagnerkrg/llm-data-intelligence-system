"""Upload CSV/XLSX -> base isolada -> pergunta com fontes (#346).

Cada (conta, contexto) tem arquivo proprio nomeado por hash, JSON
atomico 0600. As linhas tratadas ficam somente nessa base: nunca
entram no indice global nem na base de outra conta. A pergunta do
app e deterministica sobre os dados enviados (soma, media, extremos,
contagem e agrupamento), sempre com fonte rastreavel e sem inventar
numero. XLSX le a aba principal com a biblioteca padrao (zip+xml),
sem dependencia nova; abas adicionais e juncoes seguem gap declarado.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import threading
import unicodedata
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree

from src.spreadsheet.pipeline import SpreadsheetPipeline

CONTEXTS = ("personal", "corporate")
# Limite aprovado pelo dono em 2026-12-21 (PC e celular): 30 MB por
# arquivo, ate 20.000 linhas e 50 colunas. A leitura e incremental e
# para no limite, para proteger a memoria do servidor (Moto G7).
MAX_UPLOAD_BYTES = 30 * 1024 * 1024
MAX_ROWS = 20000
MAX_COLUMNS = 50
MAX_CELL_CHARS = 2000
MAX_XLSX_UNCOMPRESSED = 90 * 1024 * 1024
MAX_XLSX_ENTRIES = 200
_lock = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _norm(text) -> str:
    s = unicodedata.normalize("NFKD", str(text).strip())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).casefold()


def _headers(raw) -> list[str]:
    if len(raw) > MAX_COLUMNS:
        raise ValueError(
            f"planilha acima do limite de {MAX_COLUMNS} colunas")
    headers, seen = [], {}
    for i, value in enumerate(raw):
        name = re.sub(r"\s+", " ", str(value or "").strip()) or f"coluna_{i + 1}"
        name = name[:120]
        if name in seen:
            seen[name] += 1
            name = f"{name}_{seen[name]}"
        else:
            seen[name] = 1
        headers.append(name)
    if not headers:
        raise ValueError("planilha sem colunas")
    return headers


def _row_dict(headers, raw) -> dict:
    if len(raw) > MAX_COLUMNS:
        raise ValueError(
            f"planilha acima do limite de {MAX_COLUMNS} colunas")
    row = {}
    for i, header in enumerate(headers):
        value = raw[i] if i < len(raw) else ""
        if isinstance(value, str):
            value = value[:MAX_CELL_CHARS]
        row[header] = value
    return row


def _rows_from_grid(grid) -> list[dict]:
    grid = [row for row in grid if any(str(c or "").strip() for c in row)]
    if len(grid) < 2:
        raise ValueError("planilha precisa de cabecalho e ao menos uma linha")
    if len(grid) - 1 > MAX_ROWS:
        raise ValueError(
            f"planilha acima do limite de {MAX_ROWS} linhas")
    headers = _headers(grid[0])
    return [_row_dict(headers, raw) for raw in grid[1:]]


def parse_csv(raw: bytes) -> list[dict]:
    """Leitura incremental: para ao passar do limite de linhas."""
    if b"\x00" in raw[:65536]:
        raise ValueError("arquivo CSV invalido")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=";,\t|")
    except csv.Error:
        dialect = csv.excel
    headers = None
    rows = []
    for raw_row in csv.reader(io.StringIO(text), dialect):
        if not any(str(c or "").strip() for c in raw_row):
            continue
        if headers is None:
            headers = _headers(raw_row)
            continue
        if len(rows) >= MAX_ROWS:
            raise ValueError(
                f"planilha acima do limite de {MAX_ROWS} linhas")
        rows.append(_row_dict(headers, raw_row))
    if headers is None or not rows:
        raise ValueError(
            "planilha precisa de cabecalho e ao menos uma linha")
    return rows


def _col_index(ref: str) -> int:
    letters = re.match(r"[A-Z]+", ref or "")
    if not letters:
        return 0
    n = 0
    for ch in letters.group(0):
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def parse_xlsx(raw: bytes) -> list[dict]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise ValueError("arquivo XLSX invalido") from None
    infos = archive.infolist()
    if len(infos) > MAX_XLSX_ENTRIES:
        raise ValueError("arquivo XLSX invalido")
    total = sum(info.file_size for info in infos)
    if total > MAX_XLSX_UNCOMPRESSED:
        raise ValueError("arquivo XLSX acima do limite descompactado")
    names = set(archive.namelist())
    # Conteudo, nao so extensao: pacote XLSX real tem estes membros.
    if "[Content_Types].xml" not in names or (
            "xl/workbook.xml" not in names):
        raise ValueError("arquivo XLSX invalido")
    shared = []
    if "xl/sharedStrings.xml" in names:
        root = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
        for item in root:
            shared.append("".join(
                node.text or "" for node in item.iter()
                if node.tag.endswith("}t")))
    sheets = sorted(n for n in names
                    if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n))
    if not sheets:
        raise ValueError("arquivo XLSX sem aba legivel")
    try:
        root = ElementTree.fromstring(archive.read(sheets[0]))
    except ElementTree.ParseError:
        raise ValueError("arquivo XLSX invalido") from None
    grid = []
    for row_el in root.iter():
        if not row_el.tag.endswith("}row"):
            continue
        cells = {}
        for cell in row_el:
            if not cell.tag.endswith("}c"):
                continue
            idx = _col_index(cell.get("r", ""))
            kind = cell.get("t", "")
            value = ""
            for child in cell:
                if child.tag.endswith("}v"):
                    value = child.text or ""
                elif child.tag.endswith("}is"):
                    value = "".join(
                        n.text or "" for n in child.iter()
                        if n.tag.endswith("}t"))
            if kind == "s" and value.isdigit() and int(value) < len(shared):
                value = shared[int(value)]
            elif kind in ("str", "inlineStr"):
                pass
            elif value:
                try:
                    number = float(value)
                    value = int(number) if number.is_integer() else number
                except ValueError:
                    pass
            cells[idx] = value
        if cells:
            if max(cells) + 1 > MAX_COLUMNS:
                raise ValueError(
                    f"planilha acima do limite de {MAX_COLUMNS} colunas")
            grid.append([cells.get(i, "") for i in range(max(cells) + 1)])
        if len(grid) > MAX_ROWS + 1:
            raise ValueError(
                f"planilha acima do limite de {MAX_ROWS} linhas")
    return _rows_from_grid(grid)


def parse_upload(filename: str, raw: bytes) -> list[dict]:
    if not raw:
        raise ValueError("arquivo vazio")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise ValueError(
            "arquivo acima do limite de 30 MB da demonstracao; "
            "reduza o arquivo ou assine um plano pago")
    name = Path(str(filename or "")).name
    suffix = Path(name).suffix.casefold()
    if suffix == ".csv":
        return parse_csv(raw)
    if suffix == ".xlsx":
        return parse_xlsx(raw)
    raise ValueError("formato nao suportado: envie CSV ou XLSX")


class AppDatasetStore:
    """JSON atomico 0600, um arquivo por (conta, contexto)."""

    def __init__(self, root=None):
        self.root = Path(
            root or os.environ.get("LLM_APP_DATASETS_DIR")
            or "data/app-datasets")

    def _path(self, account, context):
        if context not in CONTEXTS:
            raise ValueError("contexto invalido")
        if not account or not str(account).strip():
            raise ValueError("conta invalida")
        digest = hashlib.sha256(
            f"{account}\x00{context}".encode("utf-8")).hexdigest()
        return self.root / f"{digest}.json"

    def _load(self, account, context):
        path = self._path(account, context)
        if not path.exists():
            return {"account": account, "context": context, "datasets": {}}
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("account") != account or data.get("context") != context:
            return {"account": account, "context": context, "datasets": {}}
        data.setdefault("datasets", {})
        return data

    def _save(self, data):
        path = self._path(data["account"], data["context"])
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True),
                       encoding="utf-8")
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
        os.chmod(path, 0o600)

    def ingest(self, account, context, filename, raw):
        rows = parse_upload(filename, raw)
        source = Path(str(filename)).name[:160]
        pipeline = SpreadsheetPipeline(source=source)
        treated, report = pipeline.process(rows)
        dataset_id = hashlib.sha256(
            f"{source}\x00{len(raw)}\x00".encode()
            + hashlib.sha256(raw).digest()).hexdigest()[:16]
        columns = sorted({c for r in treated for c in r if c != "_source"})
        record = {
            "id": dataset_id, "source": source, "columns": columns,
            "rows": treated, "created_at": _now(),
            "quality": {
                "rows_read": report.rows_read,
                "rows_kept": report.rows_kept,
                "duplicates_exact": report.duplicates_exact,
                "nulls_by_column": report.nulls_by_column,
                "anomalies": len(report.anomalies),
            },
        }
        with _lock:
            data = self._load(account, context)
            data["datasets"][dataset_id] = record
            self._save(data)
        return self._summary(record)

    @staticmethod
    def _summary(record):
        return {"id": record["id"], "source": record["source"],
                "columns": record["columns"],
                "rows_kept": record["quality"]["rows_kept"],
                "quality": record["quality"],
                "created_at": record["created_at"]}

    def list_datasets(self, account, context):
        with _lock:
            data = self._load(account, context)
        return [self._summary(r) for r in sorted(
            data["datasets"].values(),
            key=lambda r: r["created_at"], reverse=True)]

    def delete(self, account, context, dataset_id):
        with _lock:
            data = self._load(account, context)
            if dataset_id not in data["datasets"]:
                return False
            del data["datasets"][dataset_id]
            self._save(data)
            return True

    def _dataset(self, account, context, dataset_id=None):
        with _lock:
            data = self._load(account, context)
        if not data["datasets"]:
            return None
        if dataset_id:
            return data["datasets"].get(dataset_id)
        return max(data["datasets"].values(), key=lambda r: r["created_at"])

    def ask(self, account, context, question, dataset_id=None):
        if not str(question or "").strip():
            raise ValueError("pergunta invalida")
        record = self._dataset(account, context, dataset_id)
        if record is None:
            return None
        rows, columns = record["rows"], record["columns"]
        q = _norm(question)
        numeric = [c for c in columns if any(
            isinstance(r.get(c), (int, float)) for r in rows)]
        mentioned = [c for c in columns if _norm(c) in q]
        num_col = next((c for c in mentioned if c in numeric), None)
        if num_col is None and len(numeric) == 1:
            num_col = numeric[0]
        group_col = next(
            (c for c in mentioned if c != num_col and c not in numeric),
            None)
        sources = [{"source": record["source"],
                    "detail": f"{len(rows)} linhas tratadas",
                    "columns": columns}]

        def fmt(value):
            if isinstance(value, float) and not value.is_integer():
                return f"{value:,.2f}".replace(",", "X").replace(
                    ".", ",").replace("X", ".")
            return f"{int(value):,}".replace(",", ".")

        if any(w in q for w in ("quantas linhas", "quantos registros",
                                "quantidade de linhas")):
            return {"answer": f"A planilha {record['source']} tem "
                              f"{fmt(len(rows))} linhas tratadas.",
                    "sources": sources, "dataset_id": record["id"]}
        if any(w in q for w in ("colunas", "campos")) and not num_col:
            return {"answer": "Colunas de " + record["source"] + ": "
                              + ", ".join(columns) + ".",
                    "sources": sources, "dataset_id": record["id"]}
        if num_col is None:
            totals = []
            for col in numeric[:5]:
                vals = [r[col] for r in rows
                        if isinstance(r.get(col), (int, float))]
                totals.append(f"{col}: total {fmt(sum(vals))}")
            detail = "; ".join(totals) or "sem coluna numerica"
            return {"answer": f"Resumo de {record['source']} "
                              f"({fmt(len(rows))} linhas): {detail}. "
                              "Pergunte pela soma, media, maximo, "
                              "minimo ou total por grupo de uma coluna.",
                    "sources": sources, "dataset_id": record["id"]}
        vals = [r[num_col] for r in rows
                if isinstance(r.get(num_col), (int, float))]
        if group_col and any(w in q for w in ("por ", "cada", "grupo")):
            groups = {}
            for r in rows:
                if isinstance(r.get(num_col), (int, float)):
                    key = str(r.get(group_col) or "(vazio)")
                    groups[key] = groups.get(key, 0) + r[num_col]
            lines = [f"{k}: {fmt(v)}" for k, v in sorted(
                groups.items(), key=lambda kv: kv[1], reverse=True)[:20]]
            answer = (f"Total de {num_col} por {group_col} em "
                      f"{record['source']}: " + "; ".join(lines) + ".")
        elif any(w in q for w in ("media", "média")):
            answer = (f"A media de {num_col} em {record['source']} e "
                      f"{fmt(sum(vals) / len(vals))} "
                      f"({fmt(len(vals))} valores).")
        elif any(w in q for w in ("maximo", "maior")):
            answer = (f"O maior valor de {num_col} em "
                      f"{record['source']} e {fmt(max(vals))}.")
        elif any(w in q for w in ("minimo", "menor")):
            answer = (f"O menor valor de {num_col} em "
                      f"{record['source']} e {fmt(min(vals))}.")
        elif any(w in q for w in ("quantos", "quantidade", "contagem")):
            answer = (f"{record['source']} tem {fmt(len(vals))} "
                      f"valores numericos em {num_col}.")
        else:
            answer = (f"O total de {num_col} em {record['source']} e "
                      f"{fmt(sum(vals))} ({fmt(len(vals))} valores).")
        sources[0]["detail"] = (
            f"coluna {num_col}, {len(vals)} valores numericos")
        return {"answer": answer, "sources": sources,
                "dataset_id": record["id"]}
