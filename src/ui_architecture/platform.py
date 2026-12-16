"""Declared-evidence gate for the UI blueprint (issue #101).

Ready only when a fresh, independently approved declaration maps every
required topic to a document and declares validation against the
V1.29 API/UI contract, the V1.30 security/governance baseline,
accessibility and responsive checks. Empty = "insufficient data".
Ready means the blueprint is declared complete; it does not prove a
future UI implementation is accessible or secure — that is verified
per implementation issue.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .catalog import ALL_TOPICS, COMPONENTS, NAVIGATION, PAGES, REQUIRED_TOPICS
from .config import UiArchitectureConfig
from .store import JsonlStore, reject_secret_fields
from .tokens import contrast_report

DISCLAIMER = ("ready means a fresh approved declaration maps every "
              "blueprint topic to a document and declares V1.29/V1.30, "
              "accessibility and responsive validation; it does not "
              "prove a future UI implementation is accessible or secure")
VALIDATIONS = ("validated_v1_29_contract", "validated_v1_30_security",
               "validated_accessibility", "validated_responsive")


def _parse(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


class UiArchitecturePlatform:
    def __init__(self, config: UiArchitectureConfig | None = None,
                 store: JsonlStore | None = None):
        self.config = config or UiArchitectureConfig()
        self.store = store or JsonlStore(self.config.store_path)
        declarations = [r for r in self.store.records
                        if r.get("kind") == "ui_architecture_declaration"]
        self._declaration = declarations[-1] if declarations else None

    def declare(self, payload: dict) -> dict:
        if not isinstance(payload, dict):
            raise ValueError("declaration must be a mapping")
        reject_secret_fields(payload)
        topics = payload.get("topics") or {}
        if not isinstance(topics, dict):
            raise ValueError("topics must map topic -> document reference")
        unknown = sorted(set(topics) - set(ALL_TOPICS))
        if unknown:
            raise ValueError(f"unknown topics: {unknown}")
        for topic, ref in topics.items():
            if not isinstance(ref, str) or not ref.strip():
                raise ValueError(f"topic {topic} needs a document ref")
            if "://" in ref and not ref.startswith("https://"):
                raise ValueError(f"topic {topic} ref must be https or path")
        record = {
            "kind": "ui_architecture_declaration",
            "declared_by": payload.get("declared_by"),
            "approved_by": payload.get("approved_by"),
            "declared_at": payload.get("declared_at"),
            "validations": {name: payload.get(name) is True
                            for name in VALIDATIONS},
            "topics": [{"topic": name, "doc_ref": topics[name]}
                       for name in ALL_TOPICS if name in topics],
        }
        reject_secret_fields(record)
        self.store.append(record)
        self._declaration = record
        return self.gate()

    def gate(self, now: datetime | None = None) -> dict:
        now = now or datetime.now(timezone.utc)
        contrast = contrast_report()
        if not self._declaration:
            return {"ready": False, "status": "insufficient data",
                    "blockers": ["no declaration"],
                    "contrast_all_pass_aa": contrast["all_pass"],
                    "disclaimer": DISCLAIMER, "cost": 0.0}
        declaration = self._declaration
        covered = {item["topic"] for item in declaration.get("topics", [])}
        blockers = []
        missing = [t for t in ALL_TOPICS if t not in covered]
        if missing:
            blockers.append(f"missing topics: {missing}")
        validations = declaration.get("validations") or {}
        for name in VALIDATIONS:
            if not validations.get(name):
                blockers.append(f"validation not declared: {name}")
        if not contrast["all_pass"]:
            blockers.append("design token contrast below WCAG AA")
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
                "contrast_all_pass_aa": contrast["all_pass"],
                "disclaimer": DISCLAIMER, "cost": 0.0}

    def summary(self) -> dict:
        return {"gate": self.gate(),
                "areas": {area: list(topics) for area, topics
                          in REQUIRED_TOPICS.items()},
                "pages": PAGES, "navigation": list(NAVIGATION),
                "components": {k: list(v) for k, v in COMPONENTS.items()},
                "cost": 0.0}
