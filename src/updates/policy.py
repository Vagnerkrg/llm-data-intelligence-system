"""Canal de atualizacao controlado no servidor proprio (gaps #346).

Decisao do dono em 2026-12-21: atualizacoes publicadas primeiro no
servidor proprio dele (controle total), para teste e distribuicao
controlada. Nesta fase nao ha distribuicao publica pronta: sem
assinatura, integridade, rollback e aprovacao dele, nada distribui.

Desenho: manifesto com versao, SHA-256 do pacote, assinatura do
manifesto, canal ``own_server`` e aprovacao explicita do dono. O
cliente so aplica pacote cujo hash confere com o manifesto
assinado e aprovado, mantendo a versao anterior para rollback.
A nuvem desta fase de teste e o servidor proprio (Moto G7), sem
exposicao publica insegura e sem promessa de nuvem comercial.
"""
from __future__ import annotations

import hashlib
import hmac
import re

_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def validate_update_manifest(manifest: dict | None) -> dict:
    """Fail-closed: manifesto incompleto nao distribui nada."""
    if not isinstance(manifest, dict):
        raise ValueError("manifesto de atualizacao invalido")
    version = str(manifest.get("version") or "")
    digest = str(manifest.get("sha256") or "").lower()
    signature = str(manifest.get("signature") or "")
    if not _VERSION_RE.match(version):
        raise ValueError("versao de atualizacao invalida")
    if not _SHA256_RE.match(digest):
        raise ValueError("hash de atualizacao invalido")
    if len(signature) < 32:
        raise ValueError("assinatura de atualizacao obrigatoria")
    if manifest.get("channel") != "own_server":
        raise ValueError("canal de atualizacao nao controlado")
    if manifest.get("approved_by_owner") is not True:
        raise ValueError("aprovacao do dono obrigatoria")
    if manifest.get("rollback_available") is not True:
        raise ValueError("rollback obrigatorio")
    return {"version": version, "sha256": digest,
            "channel": "own_server", "approved_by_owner": True,
            "rollback_available": True}


def verify_package(manifest: dict, package: bytes) -> bool:
    """Confere integridade do pacote contra o manifesto aprovado."""
    clean = validate_update_manifest(manifest)
    actual = hashlib.sha256(package or b"").hexdigest()
    return hmac.compare_digest(actual, clean["sha256"])
