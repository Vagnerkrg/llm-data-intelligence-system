"""Readiness platform facade (V1.32 #163)."""
from __future__ import annotations

from src.readiness.checks import evaluate
from src.readiness.config import ENVIRONMENTS, ReadinessConfig
from src.readiness.models import DEFAULT_CHECKS, Evidence, Waiver
from src.readiness.reports import build_report
from src.readiness.store import ReadinessStore

_CHECK_IDS = {c[0] for c in DEFAULT_CHECKS}


class ReadinessPlatform:
    def __init__(self, config: ReadinessConfig | None = None):
        self.config = config or ReadinessConfig.from_env()
        self.store = ReadinessStore(self.config.data_dir)

    def record_evidence(self, check_id: str, status: str,
                        environment: str = "development", source: str = "",
                        detail: str = "", timestamp: str = "") -> dict:
        if check_id not in _CHECK_IDS:
            return {"error": "unknown check_id", "check_id": check_id}
        if status not in ("pass", "fail"):
            return {"error": "status must be pass or fail"}
        if environment not in ENVIRONMENTS:
            return {"error": "unknown environment"}
        ev = Evidence(check_id=check_id, status=status,
                      environment=environment, source=source, detail=detail)
        if timestamp:
            ev.timestamp = timestamp
        self.store.append("evidence.jsonl", ev.to_dict())
        self.store.audit("evidence", {"check_id": check_id,
                                      "status": status,
                                      "environment": environment})
        return ev.to_dict()

    def add_waiver(self, check_id: str, reason: str, owner: str,
                   expires_at: str, approved: bool = False,
                   environment: str = "production") -> dict:
        if check_id not in _CHECK_IDS:
            return {"error": "unknown check_id", "check_id": check_id}
        if not reason or not owner or not expires_at:
            return {"error": "waiver requires reason, owner and expires_at"}
        w = Waiver(check_id=check_id, reason=reason, owner=owner,
                   expires_at=expires_at, approved=approved,
                   environment=environment)
        self.store.append("waivers.jsonl", w.to_dict())
        self.store.audit("waiver", {"check_id": check_id, "owner": owner,
                                    "approved": approved})
        return w.to_dict()

    def evaluate(self, environment: str | None = None) -> dict:
        env = environment or self.config.environment
        if env not in ENVIRONMENTS:
            return {"error": "unknown environment"}
        return evaluate(self.config, self.store.evidence(),
                        self.store.waivers(), env)

    def gate(self, environment: str | None = None) -> dict:
        result = self.evaluate(environment)
        if "error" in result:
            return result
        return {"environment": result["environment"],
                "verdict": result["verdict"],
                "allowed": result["verdict"] == "ready",
                "coverage": result["coverage"],
                "blockers_open": result["blockers_open"]}

    def report(self, name: str, environment: str | None = None) -> dict:
        result = self.evaluate(environment)
        if "error" in result:
            return result
        return build_report(name, result)
