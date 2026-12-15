"""Incident Response & Operational Recovery (#138).

Ciclo deteccao->classificacao->resposta->mitigacao->recuperacao
->validacao->resolucao->revisao pos-incidente, severidade
SEV-1..SEV-4, owner e timeline obrigatorios, escalonamento
em SEV-1/SEV-2, validacao (health/dados/seguranca/
observabilidade/execucao cognitiva) antes de resolver,
metricas MTTD/MTTA/MTTR, segredo rejeitado e nenhuma acao
real executada por este catalogo (declarado/auditavel).
"""
from __future__ import annotations

SEVERITIES = ("SEV-1", "SEV-2", "SEV-3", "SEV-4")
TYPES = ("application", "api", "database", "storage", "network",
         "provider", "deployment", "security", "data_recovery",
         "observability", "resource_exhaustion", "cost", "cognitive")
RUNBOOKS = tuple(f"{t}_runbook" for t in TYPES)
LIFECYCLE = ("detected", "classified", "mitigating", "recovering",
             "validating", "monitoring", "resolved", "reviewed")
VALIDATIONS = ("health", "data", "security", "observability", "cognitive")
MITIGATIONS = ("failover", "rollback", "restart", "scaling",
               "traffic_shift", "dependency_isolation", "degraded_mode")
FORBIDDEN = ("senha", "password", "secret", "token", "api_key")


class IncidentResponse:
    def __init__(self):
        self.incidents = {}
        self.audit = []

    def create(self, incident_id, incident_type, severity, owner,
               detected_at=None, correlation_id="", evidence=""):
        if not all(str(x or "").strip() for x in
                   (incident_id, owner)):
            return {"status": "insufficient_data"}
        if incident_type not in TYPES or severity not in SEVERITIES:
            return {"status": "insufficient_data"}
        if any(k in str(evidence).lower() for k in FORBIDDEN):
            return {"status": "rejected_secret"}
        if incident_id in self.incidents:
            return {"status": "already_created"}
        self.incidents[incident_id] = {
            "id": incident_id, "type": incident_type,
            "severity": severity, "owner": owner,
            "runbook": f"{incident_type}_runbook",
            "state": "detected", "detected_at": detected_at,
            "acknowledged_at": None, "recovered_at": None,
            "resolved_at": None, "correlation_id": correlation_id,
            "validations": {}, "timeline": ["detected"],
            "escalated": severity in ("SEV-1", "SEV-2")}
        self.audit.append({"event": "create", "incident": incident_id,
                           "severity": severity})
        return {"created": True, "incident_id": incident_id,
                "escalated": self.incidents[incident_id]["escalated"],
                "runbook": self.incidents[incident_id]["runbook"]}

    def acknowledge(self, incident_id, at):
        inc = self.incidents.get(incident_id)
        if inc is None or at is None:
            return {"status": "insufficient_data"}
        inc["acknowledged_at"] = at
        inc["timeline"].append("acknowledged")
        return {"acknowledged": True, "incident_id": incident_id}

    def advance(self, incident_id, target, mitigation=None,
                emergency=False, approved=False, at=None):
        inc = self.incidents.get(incident_id)
        if inc is None or target not in LIFECYCLE:
            return {"status": "insufficient_data", "advanced": False}
        idx = LIFECYCLE.index(inc["state"])
        expected = LIFECYCLE[idx + 1] if idx + 1 < len(LIFECYCLE) else None
        if target != expected:
            return {"status": "blocked_order", "advanced": False,
                    "expected": expected}
        if target == "mitigating" and mitigation not in MITIGATIONS:
            return {"status": "insufficient_data", "advanced": False}
        if emergency and not approved:
            return {"status": "blocked_approval", "advanced": False}
        if target == "resolved":
            missing = [v for v in VALIDATIONS
                       if not inc["validations"].get(v)]
            if missing:
                return {"status": "blocked_validation",
                        "advanced": False, "missing": missing}
            inc["resolved_at"] = at
        if target == "monitoring":
            inc["recovered_at"] = at
        inc["state"] = target
        inc["timeline"].append(target)
        self.audit.append({"event": "advance", "incident": incident_id,
                           "target": target, "mitigation": mitigation,
                           "emergency": bool(emergency)})
        return {"advanced": True, "incident_id": incident_id,
                "state": target}

    def validate(self, incident_id, checks):
        inc = self.incidents.get(incident_id)
        if inc is None or not isinstance(checks, dict) or not checks:
            return {"status": "insufficient_data"}
        for name, ok in checks.items():
            if name in VALIDATIONS:
                inc["validations"][name] = bool(ok)
        missing = [v for v in VALIDATIONS if not inc["validations"].get(v)]
        return {"validated": not missing, "missing": missing}

    def review(self, incident_id, root_cause, corrective_actions):
        inc = self.incidents.get(incident_id)
        if inc is None or not str(root_cause or "").strip() \
                or not corrective_actions:
            return {"status": "insufficient_data"}
        if any(k in str(root_cause).lower() for k in FORBIDDEN):
            return {"status": "rejected_secret"}
        if inc["state"] != "resolved":
            return {"status": "blocked_order", "expected": "resolved"}
        inc["state"] = "reviewed"
        inc["timeline"].append("reviewed")
        self.audit.append({"event": "review", "incident": incident_id,
                           "actions": len(corrective_actions)})
        return {"reviewed": True, "incident_id": incident_id,
                "corrective_actions": list(corrective_actions)}

    def metrics(self, incident_id, started_at=None):
        inc = self.incidents.get(incident_id)
        if inc is None or inc["detected_at"] is None:
            return {"status": "insufficient_data"}
        def diff(a, b):
            return None if a is None or b is None else float(a) - float(b)
        return {"mttd_seconds": diff(inc["detected_at"], started_at),
                "mtta_seconds": diff(inc["acknowledged_at"],
                                     inc["detected_at"]),
                "mttr_recover_seconds": diff(inc["recovered_at"],
                                             inc["detected_at"]),
                "mttr_resolve_seconds": diff(inc["resolved_at"],
                                             inc["detected_at"])}

    def artifact(self):
        return {"catalog": "incident_response",
                "severities": list(SEVERITIES), "types": list(TYPES),
                "runbooks": list(RUNBOOKS), "lifecycle": list(LIFECYCLE),
                "validations": list(VALIDATIONS),
                "mitigations": list(MITIGATIONS),
                "incidents": list(self.incidents.values()),
                "audit_events": len(self.audit),
                "secrets_in_artifact": False}
