"""Telas reais servidas pelas rotas reais (gaps #346, item 3 / #257).

GET /app e /app/ servem frontend/index.html; /app/<arquivo> serve
somente arquivos dentro de frontend/ (caminho resolvido e conferido,
sem listagem de diretorio, sem sair da pasta). As artes oficiais de
branding sao servidas decodificadas, com hash conferido, em
/assets/branding/<grupo>/<arquivo> -- o caminho que o manifest PWA e
as telas ja referenciam. Nada aqui expoe dado de cliente: sao os
arquivos publicos da interface e da marca.
"""
from __future__ import annotations

import mimetypes
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response

from src.branding.assets import asset_bytes, catalog

router = APIRouter()

REPO_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_DIR = REPO_ROOT / "frontend"


def _frontend_file(relative: str) -> Path:
    candidate = (FRONTEND_DIR / relative).resolve()
    if FRONTEND_DIR.resolve() not in candidate.parents:
        raise HTTPException(status_code=404, detail="not found")
    if not candidate.is_file():
        raise HTTPException(status_code=404, detail="not found")
    return candidate


@router.get("/app", include_in_schema=False)
@router.get("/app/", include_in_schema=False)
def app_index():
    return FileResponse(
        _frontend_file("index.html"), media_type="text/html")


_MEDIA_TYPES = {
    ".webmanifest": "application/manifest+json",
    ".js": "text/javascript",
    ".css": "text/css",
    ".html": "text/html",
}


@router.get("/app/{path:path}", include_in_schema=False)
def app_static(path: str):
    target = _frontend_file(path)
    media_type = _MEDIA_TYPES.get(target.suffix) or (
        mimetypes.guess_type(target.name)[0]
        or "application/octet-stream")
    headers = {}
    if target.name == "service-worker.js":
        # Escopo do PWA limitado a /app; nunca cachear o proprio SW.
        headers = {"Service-Worker-Allowed": "/app/",
                   "Cache-Control": "no-cache"}
    return FileResponse(target, media_type=media_type, headers=headers)


@router.get("/assets/branding/{group}/{name}", include_in_schema=False)
def branding_asset(group: str, name: str):
    destino = f"assets/branding/{group}/{name}"
    known = {entry["destino"] for entry in catalog()}
    if destino not in known:
        raise HTTPException(status_code=404, detail="not found")
    try:
        raw = asset_bytes(destino)
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=404, detail="not found") from exc
    media_type = mimetypes.guess_type(name)[0] or (
        "application/octet-stream")
    return Response(content=raw, media_type=media_type)
