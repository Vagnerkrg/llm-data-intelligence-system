"""Declared Security & Governance architecture baseline (issue #91).

Architecture definition only: this module records and validates declared
boundaries, relations, principles and policies. It does not authenticate,
authorize, scan, or enforce anything at runtime, and a "ready" verdict
means the architecture is completely declared and reviewed -- it does not
prove the running system is secure. Empty input is "insufficient data".
"""
from __future__ import annotations
from datetime import datetime, timezone
from .config import SecurityArchitectureConfig
from .models import CATEGORIES
from .store import JsonlStore, reject_secrets

DISCLAIMER = ("Declared architecture baseline only; ready means completely "
              "declared and reviewed, not that the system is secure.")

def _now(value=None):
    if value:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc)

class SecurityArchitecturePlatform:
    def __init__(self, config=None, store=None):
        self.config = config or SecurityArchitectureConfig.from_env()
        self.store = store or JsonlStore(self.config.store_path)
        self.items = {}   # (category, name) -> declaration
        self.contexts = []
        for rec in self.store.records:
            self._apply(rec)

    def _apply(self, rec):
        kind = rec.get("kind")
        if kind == "declaration":
            self.items[(rec["category"], rec["name"])] = rec
        elif kind == "approval":
            item = self.items.get((rec["category"], rec["name"]))
            if item: item["approval"] = rec
        elif kind == "security_context":
            self.contexts.append(rec)

    # --- declarations -------------------------------------------------
    def declare(self, payload):
        reject_secrets(payload)
        category, name = payload.get("category"), payload.get("name")
        if category not in CATEGORIES:
            raise ValueError(f"unknown category: {category}")
        if name not in CATEGORIES[category]:
            raise ValueError(f"unknown {category}: {name}")
        for field in ("owner", "description", "declared_by"):
            if not str(payload.get(field) or "").strip():
                raise ValueError(f"{field} is required")
        if category == "boundary":
            if not str(payload.get("enforcement_point") or "").strip():
                raise ValueError("boundary requires enforcement_point")
            if payload.get("default_decision") != "deny":
                raise ValueError("boundary default_decision must be deny (fail secure)")
            if payload.get("failure_mode") != "fail_secure":
                raise ValueError("boundary failure_mode must be fail_secure")
        if category == "policy" and payload.get("exception_process") is None:
            raise ValueError("policy requires exception_process (may be 'none')")
        rec = {"kind": "declaration", "category": category, "name": name,
               "owner": payload["owner"], "description": payload["description"],
               "declared_by": payload["declared_by"],
               "enforcement_point": payload.get("enforcement_point"),
               "default_decision": payload.get("default_decision"),
               "failure_mode": payload.get("failure_mode"),
               "exception_process": payload.get("exception_process"),
               "declared_at": payload.get("declared_at") or _now().isoformat(),
               "approval": None}
        self.store.append(rec); self._apply(rec)
        return {"declared": f"{category}:{name}"}

    def approve(self, payload):
        reject_secrets(payload)
        key = (payload.get("category"), payload.get("name"))
        item = self.items.get(key)
        if not item: raise ValueError("cannot approve undeclared item")
        approver = str(payload.get("approved_by") or "").strip()
        if not approver: raise ValueError("approved_by is required")
        if approver == item["declared_by"]:
            raise ValueError("approver must differ from declared_by")
        rec = {"kind": "approval", "category": key[0], "name": key[1],
               "approved_by": approver,
               "approved_at": payload.get("approved_at") or _now().isoformat()}
        self.store.append(rec); self._apply(rec)
        return {"approved": f"{key[0]}:{key[1]}"}

    def declare_security_context(self, payload):
        """Validate the declared Security Context shape (no real identity)."""
        reject_secrets(payload)
        required = ("subject_ref", "roles", "scopes", "authentication_method",
                    "issued_at", "expires_at")
        missing = [f for f in required if not payload.get(f)]
        if missing: raise ValueError(f"security context missing: {missing}")
        if "*" in (payload.get("scopes") or []):
            raise ValueError("wildcard scope violates least privilege")
        if _now(payload["expires_at"]) <= _now(payload["issued_at"]):
            raise ValueError("expires_at must be after issued_at")
        rec = {"kind": "security_context",
               **{f: payload[f] for f in required}}
        self.store.append(rec); self._apply(rec)
        return {"security_context": "declared"}

    # --- evaluation ---------------------------------------------------
    def evaluate(self, now=None):
        now = _now(now)
        blockers, coverage = [], {}
        for category, names in CATEGORIES.items():
            done = 0
            for name in names:
                item = self.items.get((category, name))
                if not item:
                    blockers.append(f"missing {category}:{name}"); continue
                approval = item.get("approval")
                if not approval:
                    blockers.append(f"unapproved {category}:{name}"); continue
                age = (now - _now(approval["approved_at"])).days
                if age > self.config.review_max_age_days:
                    blockers.append(f"stale review {category}:{name} ({age}d)"); continue
                done += 1
            coverage[category] = {"declared_and_reviewed": done, "required": len(names)}
        total = sum(len(v) for v in CATEGORIES.values())
        done_total = sum(c["declared_and_reviewed"] for c in coverage.values())
        status = ("insufficient data" if not self.items
                  else "ready" if not blockers else "not_ready")
        return {"status": status, "ready": status == "ready",
                "coverage": coverage, "coverage_ratio": done_total / total,
                "blockers": blockers, "cost": 0.0, "disclaimer": DISCLAIMER}

    def dashboard(self):
        ev = self.evaluate()
        return {"status": ev["status"], "ready": ev["ready"],
                "coverage": ev["coverage"], "blockers": len(ev["blockers"]),
                "security_contexts_declared": len(self.contexts),
                "cost": 0.0, "disclaimer": DISCLAIMER}
