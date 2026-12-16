"""Optimization-cycle facade. Records decisions; executes nothing."""
from __future__ import annotations
from datetime import datetime, timedelta, timezone
from .config import CostOptimizationConfig
from .models import TRANSITIONS, Opportunity, reject_secrets, _money
from .store import AuditStore

REVIEW_CADENCES = {"daily_monitoring","weekly_review","monthly_finops_review",
                   "quarterly_optimization_review"}

def _now():
    return datetime.now(timezone.utc)

class CostOptimizationPlatform:
    def __init__(self, config=None, store=None):
        self.config = config or CostOptimizationConfig.from_env()
        self.store = store or AuditStore(self.config.store_path)
        self.opportunities = {}
        self.exceptions = {}
        self.reviews = []
        self._replay()

    # -- audit / replay -------------------------------------------------
    def _record(self, kind, data):
        event = {"kind": kind, "at": _now().isoformat(), "data": data}
        self.store.append(event)
        return event
    def _replay(self):
        for event in self.store.events():
            kind, data = event.get("kind"), event.get("data") or {}
            try:
                if kind == "opportunity":
                    opp = Opportunity.from_payload(data)
                    self.opportunities[opp.id] = opp
                elif kind == "transition" and data.get("id") in self.opportunities:
                    opp = self.opportunities[data["id"]]
                    opp.state = data["to"]
                    for f in ("approval","implementation","verification"):
                        if data.get(f):
                            setattr(opp, f, data[f])
                elif kind == "exception":
                    self.exceptions[data["id"]] = data
                elif kind == "review":
                    self.reviews.append(data)
            except (ValueError, KeyError, TypeError):
                continue

    # -- cycle ----------------------------------------------------------
    def register_opportunity(self, payload):
        opp = Opportunity.from_payload(payload or {})
        if opp.id in self.opportunities:
            raise ValueError(f"opportunity {opp.id} already exists")
        self.opportunities[opp.id] = opp
        self._record("opportunity", opp.to_dict())
        return {"status": "registered", "opportunity": opp.to_dict(),
                "analysis_gaps": opp.analysis_gaps(), "cost": 0.0}

    def _get(self, opp_id):
        if opp_id not in self.opportunities:
            raise ValueError(f"unknown opportunity {opp_id}")
        return self.opportunities[opp_id]

    def _transition(self, opp, to, extra=None):
        if to not in TRANSITIONS[opp.state]:
            raise ValueError(f"transition {opp.state} -> {to} not allowed")
        opp.state = to
        data = {"id": opp.id, "to": to, **(extra or {})}
        self._record("transition", data)
        return {"status": to, "opportunity": opp.to_dict(), "cost": 0.0}

    def analyze(self, opp_id):
        opp = self._get(opp_id)
        gaps = opp.analysis_gaps()
        result = self._transition(opp, "analyzed")
        result["analysis_gaps"] = gaps
        result["ready_for_approval"] = not gaps
        return result

    def approve(self, opp_id, payload):
        opp = self._get(opp_id)
        reject_secrets(payload or {})
        approver = (payload or {}).get("approver")
        if not approver:
            raise ValueError("approver is required")
        if approver == opp.owner:
            raise ValueError("approver must differ from owner")
        gaps = opp.analysis_gaps()
        if gaps:
            raise ValueError(f"cannot approve with analysis gaps: {gaps}")
        opp.approval = {"approver": approver,
                        "justification": str((payload or {}).get("justification","")),
                        "at": _now().isoformat()}
        return self._transition(opp, "approved", {"approval": opp.approval})

    def reject(self, opp_id, payload):
        opp = self._get(opp_id)
        reason = (payload or {}).get("reason")
        if not reason:
            raise ValueError("reason is required to reject")
        return self._transition(opp, "rejected", {"reason": str(reason)})

    def record_implementation(self, opp_id, payload):
        """Record that a human implemented the change elsewhere."""
        opp = self._get(opp_id)
        reject_secrets(payload or {})
        for f in ("implemented_by","change_ref"):
            if not (payload or {}).get(f):
                raise ValueError(f"{f} is required")
        if opp.environment in self.config.approval_required_environments and not opp.approval:
            raise ValueError("approval required before implementation in this environment")
        opp.implementation = {"implemented_by": str(payload["implemented_by"]),
                              "change_ref": str(payload["change_ref"]),
                              "at": _now().isoformat(),
                              "note": "recorded only; this system executes no change"}
        return self._transition(opp, "implemented", {"implementation": opp.implementation})

    def begin_verification(self, opp_id):
        return self._transition(self._get(opp_id), "verifying")

    def verify(self, opp_id, payload):
        """Post-change verification from declared measurements only.

        Realized saving = declared baseline - declared measured cost, only
        when currency and period match. Guardrails must be declared pass.
        """
        opp = self._get(opp_id)
        reject_secrets(payload or {})
        measured = _money((payload or {}).get("measured_cost"), "measured_cost")
        if measured is None:
            raise ValueError("measured_cost is required (declared measurement)")
        guardrails = dict((payload or {}).get("guardrails") or {})
        for g in ("slo","security","reliability","quality"):
            if guardrails.get(g) not in ("pass","fail"):
                raise ValueError(f"guardrails.{g} must be declared pass/fail")
        failed = [g for g, v in guardrails.items() if v == "fail"]
        realized = None
        variance = None
        if opp.baseline_cost and opp.baseline_cost["currency"] == measured["currency"] \
                and opp.baseline_cost["period"] == measured["period"]:
            realized = round(opp.baseline_cost["amount"] - measured["amount"], 6)
            if opp.estimated_saving:
                variance = round(realized - opp.estimated_saving["amount"], 6)
        opp.verification = {"measured_cost": measured, "guardrails": guardrails,
                            "realized_saving": realized,
                            "variance_vs_estimate": variance,
                            "at": _now().isoformat()}
        if failed:
            result = self._transition(opp, "rolled_back", {"verification": opp.verification})
            result["verdict"] = "guardrail_failed_rollback_recommended"
            result["failed_guardrails"] = failed
            return result
        if realized is None:
            result = {"status": "insufficient data", "opportunity": opp.to_dict(),
                      "reason": "baseline/measured currency or period mismatch or undeclared",
                      "cost": 0.0}
            self._record("transition", {"id": opp.id, "to": opp.state,
                                        "verification": opp.verification})
            return result
        result = self._transition(opp, "verified", {"verification": opp.verification})
        result["verdict"] = "verified"
        result["realized_saving"] = realized
        return result

    def close(self, opp_id):
        return self._transition(self._get(opp_id), "closed")

    # -- exceptions & reviews ------------------------------------------
    def register_exception(self, payload):
        reject_secrets(payload or {})
        for f in ("id","owner","justification","approver","expires_at"):
            if not (payload or {}).get(f):
                raise ValueError(f"{f} is required")
        if payload["approver"] == payload["owner"]:
            raise ValueError("approver must differ from owner")
        expires = datetime.fromisoformat(str(payload["expires_at"]).replace("Z","+00:00"))
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires <= _now():
            raise ValueError("expires_at must be in the future")
        if expires > _now() + timedelta(days=self.config.max_exception_days):
            raise ValueError(f"exception exceeds {self.config.max_exception_days} days")
        exc = {"id": str(payload["id"]), "owner": str(payload["owner"]),
               "justification": str(payload["justification"]),
               "approver": str(payload["approver"]),
               "expires_at": expires.isoformat(), "status": "active"}
        self.exceptions[exc["id"]] = exc
        self._record("exception", exc)
        return {"status": "registered", "exception": exc, "cost": 0.0}

    def record_review(self, payload):
        reject_secrets(payload or {})
        cadence = (payload or {}).get("cadence")
        if cadence not in REVIEW_CADENCES:
            raise ValueError(f"cadence must be one of {sorted(REVIEW_CADENCES)}")
        if not payload.get("reviewer"):
            raise ValueError("reviewer is required")
        review = {"cadence": cadence, "reviewer": str(payload["reviewer"]),
                  "notes": str(payload.get("notes","")), "at": _now().isoformat()}
        self.reviews.append(review)
        self._record("review", review)
        return {"status": "recorded", "review": review, "cost": 0.0}

    # -- dashboard ------------------------------------------------------
    def dashboard(self):
        if not self.opportunities:
            return {"status": "insufficient data", "opportunities": 0,
                    "reason": "no declared opportunities", "cost": 0.0}
        by_state, by_category = {}, {}
        estimated, realized = {}, {}
        for opp in self.opportunities.values():
            by_state[opp.state] = by_state.get(opp.state, 0) + 1
            by_category[opp.category] = by_category.get(opp.category, 0) + 1
            if opp.estimated_saving:
                k = f"{opp.estimated_saving['currency']}/{opp.estimated_saving['period']}"
                estimated[k] = round(estimated.get(k, 0.0) + opp.estimated_saving["amount"], 6)
            v = opp.verification or {}
            if v.get("realized_saving") is not None and opp.baseline_cost:
                k = f"{opp.baseline_cost['currency']}/{opp.baseline_cost['period']}"
                realized[k] = round(realized.get(k, 0.0) + v["realized_saving"], 6)
        now = _now()
        active_exc = [e for e in self.exceptions.values()
                      if datetime.fromisoformat(e["expires_at"]) > now]
        return {"status": "ok", "opportunities": len(self.opportunities),
                "by_state": by_state, "by_category": by_category,
                "declared_estimated_savings": estimated,
                "measured_realized_savings": realized,
                "active_exceptions": len(active_exc),
                "reviews_recorded": len(self.reviews), "cost": 0.0}
