"""Backup, monitoramento e alertas em producao (issue #252).

Producao observavel e recuperavel, provider-neutral e gratis nesta
etapa: backup com restore demonstrado por checksum, alerta ao dono
so em problema novo e na recuperacao, e runbook de incidente.
Sem multi-regiao/DR pago, sem segredo, sem numero inventado:
sem amostra o estado e insufficient_data.
"""
from __future__ import annotations

import hashlib

RUNBOOK = ("queda_servico", "provider_fora", "disco_cheio",
           "restore_backup", "alerta_teste")
SIGNALS = ("api", "llm", "disco", "memoria", "carga")
FORBIDDEN = ("senha", "password", "secret", "token", "api_key")


def _checksum(payload):
    return hashlib.sha256(payload).hexdigest()


class OpsRecovery:
    def __init__(self):
        self.backups = {}
        self.state = {}

    def backup(self, name, payload):
        if not str(name or "").strip() or not payload:
            return {"status": "insufficient_data"}
        data = bytes(payload)
        if any(k.encode() in data.lower() for k in FORBIDDEN):
            return {"status": "rejected_secret"}
        self.backups[str(name)] = data
        return {"backed_up": True, "name": str(name),
                "bytes": len(data), "checksum": _checksum(data)}

    def restore(self, name, expected_checksum=None):
        data = self.backups.get(str(name or ""))
        if data is None:
            return {"status": "insufficient_data", "restored": False}
        digest = _checksum(data)
        if expected_checksum and expected_checksum != digest:
            return {"restored": False, "reason": "checksum_mismatch"}
        return {"restored": True, "name": str(name), "bytes": len(data),
                "checksum": digest, "payload": data}

    def observe(self, signal, ok):
        if signal not in SIGNALS:
            return {"status": "insufficient_data"}
        previous = self.state.get(signal)
        self.state[signal] = bool(ok)
        if previous is None:
            return {"signal": signal, "ok": bool(ok), "alert": None}
        if previous and not ok:
            return {"signal": signal, "ok": False,
                    "alert": "problema_novo", "notify_owner": True}
        if not previous and ok:
            return {"signal": signal, "ok": True,
                    "alert": "recuperado", "notify_owner": True}
        return {"signal": signal, "ok": bool(ok), "alert": None}

    def health(self):
        if not self.state:
            return {"status": "insufficient_data"}
        down = [s for s, ok in self.state.items() if not ok]
        return {"status": "degradado" if down else "saudavel",
                "down": down, "observed": sorted(self.state)}

    def readiness(self):
        return {"runbook_sections": list(RUNBOOK),
                "backup_tested": bool(self.backups),
                "paid_dr": False,
                "alert_policy": "problema_novo_e_recuperacao"}
