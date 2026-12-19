"""Aprendizado isolado por cliente (gaps #346, itens 2 e 3).

Cada (conta, contexto) tem um arquivo proprio, nomeado por hash --
o identificador da conta nunca vira nome de arquivo nem aparece em
log. Pessoal e corporativo sao bases distintas; conta A nunca le a
base da conta B por esta camada. Sem consentimento explicito, nada e
aprendido nem registrado (regra do dono, #267): a planilha ainda pode
ser processada e o relatorio de qualidade devolvido, mas nenhum perfil
fica guardado.

O que e aprendido (memoria + indice + ajustes, sem treinar modelo):
- perfil das planilhas: fonte, colunas, tipos observados, linhas
  mantidas e relatorio de qualidade resumido (nunca as linhas brutas);
- sinonimos e mapa de categorias ensinados ou vindos do upload;
- significados de codigos/produtos/clientes ensinados explicitamente;
- perguntas frequentes (contagem por pergunta normalizada) e temas.

Limites honestos: a autorizacao por conta ainda e a chave global da
API (X-API-Key) + cabecalho X-Account-Id conferido contra a rota --
isso evita cruzamento acidental, nao substitui autenticacao por
conta/sessao, que segue como gap registrado na #346. Insights de
produto continuam so ideias/temas (#267); esta base e do cliente e
so ele a consulta.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from src.insights.engine import classify_theme
from src.spreadsheet.pipeline import SpreadsheetPipeline

CONTEXTS = ("personal", "corporate")
MAX_ROWS_PER_UPLOAD = 5000
MAX_FREQUENT_QUESTIONS = 200
MAX_CATEGORY_VALUES = 50

_lock = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _norm(text) -> str:
    s = unicodedata.normalize("NFKD", str(text).strip())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).casefold()


def _empty_profile(account: str, context: str) -> dict:
    return {
        "account": account,
        "context": context,
        "consent": False,
        "spreadsheets": {},
        "synonyms": {},
        "codes": {},
        "columns": {},
        "frequent_questions": {},
        "themes": {},
        "updated_at": None,
    }


class ClientLearningStore:
    """Persistencia JSON atomica, um arquivo por (conta, contexto)."""

    def __init__(self, root=None):
        self.root = Path(
            root
            or os.environ.get("LLM_CLIENT_LEARNING_DIR")
            or "data/client-learning"
        )

    # -- identidade / isolamento -------------------------------------
    def _path(self, account: str, context: str) -> Path:
        if context not in CONTEXTS:
            raise ValueError("contexto invalido")
        if not account or not str(account).strip():
            raise ValueError("conta invalida")
        digest = hashlib.sha256(
            f"{account}\x00{context}".encode("utf-8")
        ).hexdigest()
        return self.root / f"{digest}.json"

    def _load(self, account: str, context: str) -> dict:
        path = self._path(account, context)
        if not path.exists():
            return _empty_profile(account, context)
        data = json.loads(path.read_text(encoding="utf-8"))
        # Defesa em profundidade: arquivo trocado/corrompido nao vaza
        # para outra conta -- identidade divergente = base vazia.
        if data.get("account") != account or data.get("context") != context:
            return _empty_profile(account, context)
        profile = _empty_profile(account, context)
        profile.update(data)
        return profile

    def _save(self, profile: dict) -> None:
        path = self._path(profile["account"], profile["context"])
        path.parent.mkdir(parents=True, exist_ok=True)
        profile["updated_at"] = _now()
        tmp = path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(profile, ensure_ascii=False, sort_keys=True),
            encoding="utf-8",
        )
        os.replace(tmp, path)

    # -- consentimento ------------------------------------------------
    def set_consent(self, account, context, enabled, erase=False):
        with _lock:
            profile = self._load(account, context)
            if erase:
                profile = _empty_profile(account, context)
            profile["consent"] = bool(enabled)
            self._save(profile)
            return {
                "account": account,
                "context": context,
                "consent": profile["consent"],
                "erased": bool(erase),
            }

    # -- planilhas (#268 ligado ao aprendizado) -----------------------
    def ingest_spreadsheet(self, account, context, source, rows,
                           category_map=None):
        if not source or not str(source).strip():
            raise ValueError("fonte invalida")
        rows = list(rows or [])
        if len(rows) > MAX_ROWS_PER_UPLOAD:
            raise ValueError("planilha acima do limite de linhas")
        if any(not isinstance(r, dict) for r in rows):
            raise ValueError("linhas devem ser objetos")
        with _lock:
            profile = self._load(account, context)
            # Sinonimos ja aprendidos moldam o tratamento desta conta.
            merged_map = dict(profile["synonyms"])
            merged_map.update(category_map or {})
            pipeline = SpreadsheetPipeline(
                source=str(source), category_map=merged_map)
            treated, report = pipeline.process(rows)
            result = {
                "source": str(source),
                "learned": False,
                "quality": {
                    "rows_read": report.rows_read,
                    "rows_kept": report.rows_kept,
                    "duplicates_exact": report.duplicates_exact,
                    "nulls_by_column": report.nulls_by_column,
                    "anomalies": len(report.anomalies),
                },
                "columns": sorted(
                    {c for r in treated for c in r if c != "_source"}),
            }
            if not profile["consent"]:
                result["reason"] = "sem_consentimento"
                return result
            columns = {}
            for row in treated:
                for col, value in row.items():
                    if col == "_source" or value is None:
                        continue
                    info = columns.setdefault(
                        col, {"types": Counter(), "values": Counter()})
                    kind = ("number" if isinstance(value, (int, float))
                            else "text")
                    info["types"][kind] += 1
                    if kind == "text":
                        info["values"][str(value)] += 1
            profile["spreadsheets"][str(source)] = {
                "rows_kept": report.rows_kept,
                "columns": {
                    col: {
                        "types": dict(info["types"]),
                        "top_values": [
                            v for v, _ in info["values"].most_common(
                                MAX_CATEGORY_VALUES)],
                    }
                    for col, info in columns.items()
                },
                "ingested_at": _now(),
            }
            for col, info in columns.items():
                profile["columns"][col] = {
                    "types": dict(info["types"]),
                    "source": str(source),
                }
            for key, value in (category_map or {}).items():
                profile["synonyms"][_norm(key)] = value
            self._save(profile)
            result["learned"] = True
            return result

    # -- ensino explicito ---------------------------------------------
    def teach(self, account, context, kind, key, value):
        if kind not in ("synonym", "code", "column"):
            raise ValueError("tipo invalido")
        if not str(key).strip() or not str(value).strip():
            raise ValueError("chave/valor invalidos")
        with _lock:
            profile = self._load(account, context)
            if not profile["consent"]:
                return {"learned": False, "reason": "sem_consentimento"}
            if kind == "synonym":
                profile["synonyms"][_norm(key)] = str(value)
            elif kind == "code":
                profile["codes"][str(key)] = str(value)
            else:
                profile["columns"][str(key)] = {
                    "meaning": str(value), "source": "ensino"}
            self._save(profile)
            return {"learned": True, "kind": kind, "key": str(key)}

    # -- perguntas frequentes / temas ---------------------------------
    def record_question(self, account, context, question):
        if not str(question).strip():
            raise ValueError("pergunta invalida")
        with _lock:
            profile = self._load(account, context)
            if not profile["consent"]:
                return {"recorded": False, "reason": "sem_consentimento"}
            theme = classify_theme(question)
            profile["themes"][theme] = profile["themes"].get(theme, 0) + 1
            key = _norm(question)
            entry = profile["frequent_questions"].get(
                key, {"question": str(question).strip(), "count": 0})
            entry["count"] += 1
            profile["frequent_questions"][key] = entry
            if len(profile["frequent_questions"]) > MAX_FREQUENT_QUESTIONS:
                ranked = sorted(
                    profile["frequent_questions"].items(),
                    key=lambda kv: kv[1]["count"], reverse=True)
                profile["frequent_questions"] = dict(
                    ranked[:MAX_FREQUENT_QUESTIONS])
            self._save(profile)
            return {"recorded": True, "theme": theme,
                    "count": entry["count"]}

    # -- ligacao ao /ask (gaps #346) ------------------------------------
    def enrich_question(self, account, context, question):
        """Expande a pergunta com o que ESTA conta/contexto ensinou.

        Sinonimos, codigos e significados de coluna aprendidos viram um
        glossario anexado a pergunta original (nunca substituem o texto
        do cliente). Sem consentimento, ou termo desconhecido, a
        pergunta volta intacta. Base de outra conta/contexto nunca e
        consultada: o arquivo e o desta (conta, contexto) apenas.
        """
        if not str(question).strip():
            raise ValueError("pergunta invalida")
        with _lock:
            profile = self._load(account, context)
        original = str(question)
        if not profile["consent"]:
            return {"question": original, "applied": [],
                    "consent": False}
        normalized = _norm(original)
        candidates = []
        for key, value in profile["synonyms"].items():
            candidates.append(("synonym", key, str(value)))
        for key, value in profile["codes"].items():
            candidates.append(("code", _norm(key), str(value)))
        for key, info in profile["columns"].items():
            meaning = (info or {}).get("meaning")
            if meaning:
                candidates.append(("column", _norm(key), str(meaning)))
        applied = []
        seen = set()
        # Termos mais longos primeiro: "leite integral" vence "leite".
        for kind, key, value in sorted(
                candidates, key=lambda c: len(c[1]), reverse=True):
            if not key or (kind, key) in seen:
                continue
            if not re.search(
                    r"(?<!\w)" + re.escape(key) + r"(?!\w)", normalized):
                continue
            if _norm(value) in normalized:
                continue  # cliente ja escreveu o significado
            seen.add((kind, key))
            applied.append({"kind": kind, "key": key, "value": value})
            if len(applied) >= 10:
                break
        if not applied:
            return {"question": original, "applied": [],
                    "consent": True}
        glossary = "; ".join(
            f"{a['key']} = {a['value']}" for a in applied)
        return {
            "question": (
                f"{original}\n\n[contexto aprendido desta conta: "
                f"{glossary}]"),
            "applied": applied,
            "consent": True,
        }

    # -- leitura --------------------------------------------------------
    def profile(self, account, context):
        with _lock:
            profile = self._load(account, context)
        frequent = sorted(
            profile["frequent_questions"].values(),
            key=lambda e: e["count"], reverse=True)
        return {
            "account": account,
            "context": context,
            "consent": profile["consent"],
            "spreadsheets": profile["spreadsheets"],
            "synonyms": profile["synonyms"],
            "codes": profile["codes"],
            "columns": profile["columns"],
            "frequent_questions": frequent,
            "themes": profile["themes"],
            "updated_at": profile["updated_at"],
        }

    def resolve(self, account, context, term):
        """Resolve um termo usando so a base desta conta/contexto."""
        with _lock:
            profile = self._load(account, context)
        if not profile["consent"]:
            return {"status": "sem_consentimento"}
        key = _norm(term)
        if key in profile["synonyms"]:
            return {"status": "ok", "kind": "synonym",
                    "value": profile["synonyms"][key]}
        if str(term) in profile["codes"]:
            return {"status": "ok", "kind": "code",
                    "value": profile["codes"][str(term)]}
        if str(term) in profile["columns"]:
            return {"status": "ok", "kind": "column",
                    "value": profile["columns"][str(term)]}
        return {"status": "insufficient_data"}
