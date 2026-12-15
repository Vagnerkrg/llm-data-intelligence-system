"""Production Readiness Gate (#136).

Gate deterministico e auditavel: checks criticos bloqueiam a
promocao para production, warnings nunca mascaram failures,
sem evidencia o estado e insufficient_data (nunca PASS
inventado), evidencia com segredo e rejeitada, gate nao
modifica dados nem executa operacoes destrutivas.
"""
from __future__ import annotations

CHECKS = ("application", "configuration", "environment",
          "infrastructure", "iac", "security", "network",
          "database", "storage", "backup", "restore",
          "observability", "telemetry", "deployment", "scaling",
          "high_availability", "api_contract", "authentication",
          "authorization", "secrets", "dependencies", "resources",
          "cost_governance", "health", "readiness", "liveness",
          "metrics", "logs", "traces", "alerts", "dashboards",
          "rollback", "smoke", "regression")
CRITICAL = frozenset(("security", "infrastructure", "database",
                      "configuration", "secrets", "backup",
                      "observability", "health"))
FORBIDDEN = ("senha", "password", "secret", "token", "api_key")


class ProductionReadinessGate:
    def __init__(self, timeout_seconds=300):
        self.timeout_seconds = int(timeout_seconds)
        self.results = {}
        self.audit = []

    def record(self, check, passed, evidence, critical=None):
        if check not in CHECKS or not str(evidence or "").strip():
            return {"status": "insufficient_data"}
        if any(k in str(evidence).lower() for k in FORBIDDEN):
            return {"status": "rejected_secret"}
        is_critical = check in CRITICAL if critical is None else bool(critical)
        self.results[check] = {"passed": bool(passed),
                               "evidence": str(evidence).strip(),
                               "critical": is_critical}
        self.audit.append({"check": check, "passed": bool(passed),
                           "critical": is_critical})
        return {"recorded": True, "check": check,
                "critical": is_critical}

    def evaluate(self):
        missing = [c for c in CHECKS if c not in self.results]
        if missing:
            return {"verdict": "insufficient_data",
                    "deployment_blocked": True, "missing": missing,
                    "failures": [], "warnings": []}
        failures = [c for c, r in self.results.items()
                    if not r["passed"] and r["critical"]]
        warnings = [c for c, r in self.results.items()
                    if not r["passed"] and not r["critical"]]
        if failures:
            return {"verdict": "FAIL", "deployment_blocked": True,
                    "missing": [], "failures": sorted(failures),
                    "warnings": sorted(warnings),
                    "remediation": ["corrigir " + c for c in sorted(failures)]}
        if warnings:
            return {"verdict": "FAIL", "deployment_blocked": True,
                    "missing": [], "failures": [],
                    "warnings": sorted(warnings),
                    "reason": "warnings_nao_mascaram_failures"}
        return {"verdict": "PASS", "deployment_blocked": False,
                "missing": [], "failures": [], "warnings": []}

    def artifact(self):
        result = self.evaluate()
        return {"gate": "production_readiness",
                "timeout_seconds": self.timeout_seconds,
                "checks": list(CHECKS),
                "critical": sorted(CRITICAL),
                "evidence": {c: r["evidence"]
                             for c, r in self.results.items()},
                "audit_events": len(self.audit),
                "destructive": False, **result}
