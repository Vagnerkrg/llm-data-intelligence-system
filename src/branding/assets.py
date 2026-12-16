"""Catálogo e materialização das artes oficiais (app/PWA, .exe, OG).

As artes nasceram do pacote de 2026-12-16 reutilizando logo/ícone
oficiais (sem redesenho). No repositório elas vivem codificadas em
base64 (``assets/branding/**/*.b64``) porque o push por snapshot do
conector GitHub só aceita UTF-8; ``materialize_assets`` decodifica
para os destinos reais conferindo o SHA-256 de cada arquivo — arte
corrompida ou trocada falha alto, nunca é aplicada em silêncio.

Destinos canônicos:
- PWA/app: ``assets/branding/app/`` (ícones 192/512/maskable, Apple
  touch, favicons, splash) — referenciados pelo manifest e pelas
  telas (``src/pwa/manifest.py``, ``src/pwa/screens_html.py``).
- PC/.exe: ``assets/branding/exe/`` (``pergunta-ai.ico``
  multirresolução, splash, imagens do instalador) — consumidos pela
  receita ``packaging/windows/pergunta-ai.spec`` no build Windows.
- Compartilhamento: ``assets/branding/redes/og-1200x630.png``.

Capturas de loja e posts sociais são artes de divulgação/submissão,
não do binário: ficam no pacote de artes e catalogadas em
``docs/artes-aplicadas.md`` (ilustrativas, dados de exemplo).
"""
from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = REPO_ROOT / "assets" / "branding" / "manifesto-aplicado.json"


def catalog() -> tuple:
    """Entradas do manifesto aplicado (nome, grupo, destino, hash)."""
    data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    return tuple(data["artes"])


def _entry(name: str) -> dict:
    for entry in catalog():
        if entry["nome"] == name or entry["destino"] == name:
            return entry
    raise KeyError(f"arte desconhecida: {name}")


def asset_bytes(name: str) -> bytes:
    """Bytes originais da arte, com SHA-256 conferido."""
    entry = _entry(name)
    encoded = (REPO_ROOT / entry["codificado"]).read_text(encoding="ascii")
    raw = base64.b64decode(encoded, validate=False)
    if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
        raise ValueError(f"hash divergente para {entry['destino']}")
    if len(raw) != entry["bytes"]:
        raise ValueError(f"tamanho divergente para {entry['destino']}")
    return raw


def materialize_assets(dest_root, groups=("app", "exe", "redes")) -> tuple:
    """Decodifica as artes dos grupos para ``dest_root`` (hash ok).

    Retorna os caminhos gravados, relativos a ``dest_root``.
    """
    dest_root = Path(dest_root)
    written = []
    for entry in catalog():
        if entry["grupo"] not in groups:
            continue
        target = dest_root / entry["destino"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(asset_bytes(entry["nome"]))
        written.append(entry["destino"])
    return tuple(written)
