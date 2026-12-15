"""Release & Promotion (#137).

Promocao controlada Development -> Staging -> Production:
mesmo artefato imutavel promovido entre ambientes (sem
rebuild para production), identificadores unicos ligados ao
commit, gate de readiness (#136) e aprovacao obrigatorios
para production, rollback para artefato conhecido e validado,
trilha de auditoria, sem segredo no artefato e sem deploy
real executado por este catalogo (declarado/auditavel).
"""
from __future__ import annotations

ENVIRONMENTS = ("development", "staging", "production")
STRATEGIES = ("rolling", "blue_green", "canary")
FORBIDDEN = ("senha", "password", "secret", "token", "api_key")


class ReleasePromotion:
    def __init__(self, rollback_timeout_seconds=600,
                 deployment_timeout_seconds=1800,
                 health_threshold=0.99, failure_threshold=0.01):
        self.rollback_timeout_seconds = int(rollback_timeout_seconds)
        self.deployment_timeout_seconds = int(deployment_timeout_seconds)
        self.health_threshold = float(health_threshold)
        self.failure_threshold = float(failure_threshold)
        self.releases = {}
        self.audit = []

    def register(self, release_id, commit_sha, artifact_digest,
                 version, evidence=""):
        fields = [release_id, commit_sha, artifact_digest, version]
        if not all(str(f or "").strip() for f in fields):
            return {"status": "insufficient_data"}
        if any(k in str(evidence).lower() for k in FORBIDDEN):
            return {"status": "rejected_secret"}
        if release_id in self.releases:
            existing = self.releases[release_id]
            if existing["artifact_digest"] != artifact_digest:
                return {"status": "rejected_immutable"}
            return {"status": "already_registered"}
        self.releases[release_id] = {
            "release_id": release_id, "commit_sha": commit_sha,
            "artifact_digest": artifact_digest, "version": version,
            "environment": None, "known_good": False,
            "evidence": str(evidence).strip()}
        self.audit.append({"event": "register", "release": release_id})
        return {"registered": True, "release_id": release_id}

    def promote(self, release_id, target, readiness_pass=False,
                approved=False, strategy="rolling",
                emergency=False):
        release = self.releases.get(release_id)
        if release is None or target not in ENVIRONMENTS:
            return {"status": "insufficient_data", "promoted": False}
        if strategy not in STRATEGIES:
            return {"status": "insufficient_data", "promoted": False}
        current = release["environment"]
        expected = (ENVIRONMENTS[0] if current is None else
                    ENVIRONMENTS[ENVIRONMENTS.index(current) + 1]
                    if current != "production" else None)
        if target != expected:
            return {"status": "blocked_order", "promoted": False,
                    "expected": expected}
        if target == "production":
            if not readiness_pass:
                return {"status": "blocked_readiness",
                        "promoted": False}
            if not approved:
                return {"status": "blocked_approval",
                        "promoted": False}
        release["environment"] = target
        self.audit.append({"event": "promote", "release": release_id,
                           "target": target, "strategy": strategy,
                           "emergency": bool(emergency),
                           "approved": bool(approved)})
        return {"promoted": True, "release_id": release_id,
                "environment": target, "strategy": strategy,
                "artifact_digest": release["artifact_digest"]}

    def mark_known_good(self, release_id, health_rate,
                        failure_rate):
        release = self.releases.get(release_id)
        if release is None or health_rate is None:
            return {"status": "insufficient_data"}
        ok = (float(health_rate) >= self.health_threshold and
              float(failure_rate) <= self.failure_threshold)
        release["known_good"] = bool(ok)
        self.audit.append({"event": "known_good",
                           "release": release_id, "ok": bool(ok)})
        return {"known_good": bool(ok), "release_id": release_id}

    def rollback(self, release_id, previous_release_id,
                 approved=False):
        current = self.releases.get(release_id)
        previous = self.releases.get(previous_release_id)
        if current is None or previous is None:
            return {"status": "insufficient_data",
                    "rolled_back": False}
        if not previous["known_good"]:
            return {"status": "blocked_not_known_good",
                    "rolled_back": False}
        if not approved:
            return {"status": "blocked_approval",
                    "rolled_back": False}
        current["environment"] = None
        previous["environment"] = "production"
        self.audit.append({"event": "rollback",
                           "from": release_id,
                           "to": previous_release_id})
        return {"rolled_back": True, "to": previous_release_id,
                "artifact_digest": previous["artifact_digest"],
                "timeout_seconds": self.rollback_timeout_seconds}

    def artifact(self):
        return {"catalog": "release_promotion",
                "environments": list(ENVIRONMENTS),
                "strategies": list(STRATEGIES),
                "releases": list(self.releases.values()),
                "audit_events": len(self.audit),
                "rebuild_for_production": False,
                "secrets_in_artifact": False,
                "deployment_timeout_seconds":
                    self.deployment_timeout_seconds,
                "rollback_timeout_seconds":
                    self.rollback_timeout_seconds}
