"""Release evidence and blocker models (V1.32 #164)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Evidence:
    issue: int
    item: str            # one of config.CHECKLIST
    status: str          # pass | fail
    source: str = ""     # where the evidence came from (PR, CI run...)
    detail: str = ""
    timestamp: str = field(default_factory=_now)

    def to_dict(self) -> dict:
        return {"issue": self.issue, "item": self.item,
                "status": self.status, "source": self.source,
                "detail": self.detail, "timestamp": self.timestamp}


@dataclass
class Blocker:
    title: str
    issue: int | None = None
    severity: str = "critical"   # critical | major | minor
    open: bool = True
    detail: str = ""
    timestamp: str = field(default_factory=_now)

    def to_dict(self) -> dict:
        return {"title": self.title, "issue": self.issue,
                "severity": self.severity, "open": self.open,
                "detail": self.detail, "timestamp": self.timestamp}
