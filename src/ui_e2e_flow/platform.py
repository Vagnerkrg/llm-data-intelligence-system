"""Declared-evidence gate for End-to-End Cognitive User Flow (issue #117).

The gate never reads the repository and never invents coverage,
flow states or execution data: it is ready only when a fresh,
independently approved declaration maps every required topic to an
evidence reference and declares validation against issues
#103-#111/#114/#115/#116 and compatibility with V1.27-V1.30. Empty =
"insufficient data". Ready means the declared coverage exists; it
does not prove the every flow works against the real backend or
that no sensitive data can ever be rendered.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .catalog import ALL_TOPICS, REQUIRED_TOPICS
from .config import UiE2eFlowConfig
from .store import JsonlStore, reject_secret_fields

DISCLAIMER = ("ready means a fresh approved declaration maps every "
              "required topic to evidence and declares validation "
              "against related UI issues; it does not prove the flow "
              "against the real backend or privacy in runtime")

COMPATIBILITY_VERSIONS = ("v1_27", "v1_28", "v1_29", "v1_30")
RELATED_ISSUES = ("issue_103", "issue_104", "issue_105",
                  "issue_106", "issue_107", "issue_108",
                  "issue_109", "issue_110", "issue_111",
                  "issue_114", "issue_115", "issue_116")


def _parse(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


class UiE2eFlowPlatform:
    def __init__(self, config: UiE2eFlowConfig | None = None,
                 store: JsonlStore | None = None):
        self.config = config or UiE2eFlowConfig()
        self.store = store or JsonlStore(self.config.store_path)
        declarations = [r for r in self.store.records
                        if r.get("kind") == "ui_e2e_flow_declaration"]
        self._declaration = declarations[-1] if declarations else None

    def declare(self, payload: dict) -> dict:
        if not isinstance(payload, dict):
            raise ValueError("declaration must be a mapping")
        reject_secret_fields({k: v for k, v in payload.items()
                              if k != "topics"})
        topics = payload.get("topics") or {}
        if not isinstance(topics, dict):
            raise ValueError("topics must map topic -> evidence reference")
        unknown = sorted(set(topics) - set(ALL_TOPICS))
        if unknown:
            raise ValueError(f"unknown topics: {unknown}")
        for topic, ref in topics.items():
            if not isinstance(ref, str) or not ref.strip():
                raise ValueError(f"topic {topic} needs an evidence ref")
            if "://" in ref and not ref.startswith("https://"):
                raise ValueError(f"topic {topic} ref must be https or path")
        compatibility = payload.get("compatibility") or {}
        if not isinstance(compatibility, dict):
            raise ValueError("compatibility must be a mapping")
        record = {
            "kind": "ui_e2e_flow_declaration",
            "declared_by": payload.get("declared_by"),
            "approved_by": payload.get("approved_by"),
            "declared_at": payload.get("declared_at"),
            "related_issues": {
                issue: (payload.get("related_issues") or {}).get(issue)
                is True for issue in RELATED_ISSUES},
            "compatibility": {
                version: compatibility.get(version) is True
                for version in COMPATIBILITY_VERSIONS},
            "topics": [{"topic": name, "evidence_ref": topics[name]}
                       for name in ALL_TOPICS if name in topics],
        }
        reject_secret_fields(
            {k: v for k, v in record.items() if k != "topics"})
        self.store.append(record)
        self._declaration = record
        return self.gate()

    def gate(self, now: datetime | None = None) -> dict:
        now = now or datetime.now(timezone.utc)
        if not self._declaration:
            return {"ready": False, "status": "insufficient data",
                    "blockers": ["no declaration"],
                    "disclaimer": DISCLAIMER, "cost": 0.0}
        declaration = self._declaration
        covered = {item["topic"] for item in declaration.get("topics", [])}
        blockers = []
        missing = [t for t in ALL_TOPICS if t not in covered]
        if missing:
            blockers.append(f"missing topics: {missing}")
        related = declaration.get("related_issues") or {}
        for issue in RELATED_ISSUES:
            if not related.get(issue):
                blockers.append(f"related issue not validated: {issue}")
        compatibility = declaration.get("compatibility") or {}
        for version in COMPATIBILITY_VERSIONS:
            if not compatibility.get(version):
                blockers.append(f"compatibility not declared: {version}")
        declared_by = declaration.get("declared_by")
        approved_by = declaration.get("approved_by")
        if not declared_by or not approved_by or declared_by == approved_by:
            blockers.append("independent approval required")
        declared_at = _parse(declaration.get("declared_at"))
        if declared_at is None:
            blockers.append("declared_at required")
        elif declared_at > now or now - declared_at > timedelta(
                days=self.config.declaration_max_age_days):
            blockers.append("declaration stale or in the future")
        return {"ready": not blockers,
                "status": "ready" if not blockers else "blocked",
                "blockers": blockers,
                "covered": len(covered & set(ALL_TOPICS)),
                "required": len(ALL_TOPICS),
                "disclaimer": DISCLAIMER, "cost": 0.0}

    def summary(self) -> dict:
        return {"gate": self.gate(),
                "areas": {area: list(topics) for area, topics
                          in REQUIRED_TOPICS.items()},
                "cost": 0.0}
