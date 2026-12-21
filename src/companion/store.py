"""Persistencia do pareamento QR (gaps #346).

JSON atomico 0600 sob LLM_COMPANION_DIR (padrao data/companion),
mesmo padrao das outras bases do app. Guarda somente hashes de
token de convite, codigo manual e sessao do aparelho -- nenhum
token em claro, nenhuma senha, nenhum dado de cliente.
Instancia unica por enquanto; arquivo corrompido falha fechado.
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from src.companion.pairing import PairingManager


class CompanionStoreUnavailable(RuntimeError):
    """Armazenamento de pareamento indisponivel/corrompido."""


def _default_dir() -> Path:
    return Path(os.environ.get("LLM_COMPANION_DIR", "data/companion"))


class CompanionStore:
    """PairingManager persistido, isolado por conta (owner_id)."""

    def __init__(self, directory: Path | None = None) -> None:
        self._dir = Path(directory) if directory else _default_dir()
        self._path = self._dir / "pairing.json"
        self._lock = threading.Lock()
        self._manager = self._load()

    def _load(self) -> PairingManager:
        if not self._path.exists():
            return PairingManager()
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            return PairingManager.from_dict(data)
        except (OSError, ValueError, TypeError) as exc:
            raise CompanionStoreUnavailable(
                "armazenamento de pareamento indisponivel") from exc

    def _save(self) -> None:
        self._dir.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(self._manager.to_dict(), ensure_ascii=False),
            encoding="utf-8")
        os.chmod(tmp, 0o600)
        os.replace(tmp, self._path)

    def _run(self, fn, *args, **kwargs):
        with self._lock:
            result = fn(*args, **kwargs)
            self._save()
            return result

    def create_invite(self, owner_id: str, context: str) -> dict:
        return self._run(
            self._manager.create_invite, owner_id, "owner", context)

    def claim(self, pairing_id: str, credential: str,
              device_name: str, session_hash: str) -> dict:
        return self._run(self._manager.claim, pairing_id, credential,
                         device_name, session_hash=session_hash)

    def list_pending(self, owner_id: str) -> list:
        with self._lock:
            return self._manager.list_pending(owner_id)

    def approve(self, pairing_id: str, owner_id: str) -> dict:
        return self._run(self._manager.approve, pairing_id,
                         owner_id=owner_id)

    def reject(self, pairing_id: str, owner_id: str) -> bool:
        return self._run(self._manager.reject, pairing_id,
                         owner_id=owner_id)

    def list_devices(self, owner_id: str) -> list:
        with self._lock:
            return self._manager.list_devices(owner_id)

    def revoke(self, device_id: str, owner_id: str) -> bool:
        return self._run(self._manager.revoke, device_id,
                         owner_id=owner_id)

    def authenticate(self, session_token: str) -> dict | None:
        with self._lock:
            return self._manager.authenticate(session_token)

    def pending_state(self, session_token: str) -> dict | None:
        with self._lock:
            return self._manager.pending_state(session_token)
