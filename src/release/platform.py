"""Release platform facade (V1.32 #164)."""
from __future__ import annotations

from .catalog import catalog
from .config import CHECKLIST, EVIDENCE_STATUSES, ReleaseConfig
from .gate import evaluate as _evaluate
from .models import Blocker, Evidence
from .notes import release_notes as _notes
from .reports import REPORT_NAMES, build_report
from .rollout import rollout_plan as _rollout
from .store import ReleaseStore


class ReleasePlatform:
    def __init__(self, config: ReleaseConfig | None = None,
                 store: ReleaseStore | None = None):
        self.config = config or ReleaseConfig.from_env()
        self.store = store or ReleaseStore(self.config.data_dir)

    def catalog(self) -> dict:
        return {"version": self.config.version, "modules": catalog(),
                "checklist": list(CHECKLIST), "cost": 0.0}

    def record_evidence(self, issue: int, item: str, status: str,
                        source: str = "", detail: str = "",
                        timestamp: str = "") -> dict:
        if item not in CHECKLIST:
            return {"error": f"unknown checklist item: {item}",
                    "available": list(CHECKLIST)}
        if status not in EVIDENCE_STATUSES:
            return {"error": f"unknown status: {status}",
                    "available": list(EVIDENCE_STATUSES)}
        ev = Evidence(issue=issue, item=item, status=status,
                      source=source, detail=detail)
        if timestamp:
            ev.timestamp = timestamp
        self.store.add_evidence(ev.to_dict())
        self.store.audit("evidence_recorded", ev.to_dict())
        return ev.to_dict()

    def record_blocker(self, title: str, issue: int | None = None,
                       severity: str = "critical", open: bool = True,
                       detail: str = "") -> dict:
        blocker = Blocker(title=title, issue=issue, severity=severity,
                          open=open, detail=detail)
        self.store.add_blocker(blocker.to_dict())
        self.store.audit("blocker_recorded", blocker.to_dict())
        return blocker.to_dict()

    def blockers(self) -> list[dict]:
        return self.store.blockers()

    def evaluate(self) -> dict:
        return _evaluate(self.config, self.store.evidence(),
                         self.store.blockers())

    def gate(self) -> dict:
        ev = self.evaluate()
        return {"version": ev["version"], "allowed": ev["status"] == "READY",
                "status": ev["status"], "reason": ev["reason"],
                "coverage": ev["coverage"], "cost": 0.0}

    def rollout_plan(self, thresholds: dict | None = None) -> dict:
        return _rollout(self.config.version, thresholds)

    def release_notes(self) -> str:
        return _notes(self.evaluate())

    def report(self, name: str = "summary") -> dict:
        return build_report(name, self)

    def dashboard(self) -> dict:
        ev = self.evaluate()
        return {"version": ev["version"], "status": ev["status"],
                "reason": ev["reason"], "coverage": ev["coverage"],
                "modules_total": len(ev["modules"]),
                "modules_passing": sum(1 for m in ev["modules"] if m["passing"]),
                "open_critical_blockers": ev["open_critical_blockers"],
                "reports": list(REPORT_NAMES), "cost": 0.0}
