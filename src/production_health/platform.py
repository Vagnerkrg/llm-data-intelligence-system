"""Production Health & Operational Readiness (issue #127).

Modelo de saúde declarado: componentes com estado healthy/degraded/
unavailable/unknown a partir de observações frescas de liveness,
readiness, startup e dependências. Não sonda nada, não envia alertas,
não executa recuperação — avalia evidência declarada, fail-closed.
Complementa a observabilidade (#159) sem duplicá-la: aqui é a prontidão
operacional de produção (pode receber tráfego? pode fazer deploy?).
"""
from __future__ import annotations
from datetime import datetime, timezone
from .config import COMPONENTS, ProductionHealthConfig
from .models import (METRIC_FIELDS, parse_time, validate_check,
                     validate_metrics, validate_observation,
                     validate_threshold, validate_verification)
from .store import ProductionHealthStore

DISCLAIMER = ("Declared-evidence health model: no probing, paging or recovery "
              "is executed; unknown means no fresh declared observation.")

class ProductionHealthPlatform:
    def __init__(self, config=None, store=None):
        self.config = config or ProductionHealthConfig.from_env()
        self.store = store or ProductionHealthStore(self.config.store_path)
        self.checks, self.observations, self.samples = [], [], []
        self.thresholds, self.verifications = [], []
        for record in self.store.load():
            self._apply(record["kind"], record["payload"], persist=False)

    # -- registro -------------------------------------------------------
    def _apply(self, kind, payload, persist=True):
        validators = {
            "check": lambda p: validate_check(p, self.config.max_check_timeout_ms),
            "observation": validate_observation,
            "metrics": validate_metrics,
            "threshold": validate_threshold,
            "verification": validate_verification,
        }
        clean = validators[kind](payload)
        getattr(self, {"check": "checks", "observation": "observations",
                       "metrics": "samples", "threshold": "thresholds",
                       "verification": "verifications"}[kind]).append(clean)
        if persist:
            self.store.append(kind, clean)
        return clean

    def register_check(self, payload): return self._apply("check", payload)
    def record_observation(self, payload): return self._apply("observation", payload)
    def record_metrics(self, payload): return self._apply("metrics", payload)
    def declare_threshold(self, payload): return self._apply("threshold", payload)
    def record_verification(self, payload): return self._apply("verification", payload)

    # -- saúde ----------------------------------------------------------
    def _latest(self, component, check_type):
        candidates = [(i, o) for i, o in enumerate(self.observations)
                      if o["component"] == component and o["check_type"] == check_type]
        if not candidates:
            return None
        # Empate de timestamp: a declaração registrada por último vence.
        return max(candidates,
                   key=lambda pair: (parse_time(pair[1]["observed_at"]), pair[0]))[1]

    def _component_state(self, component, now):
        reasons, states = [], {}
        for check_type in ("liveness", "readiness", "startup", "dependency"):
            obs = self._latest(component, check_type)
            if obs is None:
                states[check_type] = "unknown"
                continue
            age = (now - parse_time(obs["observed_at"])).total_seconds()
            if age < 0 or age > self.config.freshness_seconds:
                states[check_type] = "unknown"
                reasons.append(f"{check_type} observation stale ({int(age)}s)")
            elif obs["status"] == "pass":
                states[check_type] = "healthy"
            elif obs["status"] == "degraded":
                states[check_type] = "degraded"
                reasons.append(f"{check_type} degraded")
            else:
                states[check_type] = "unavailable"
                reasons.append(f"{check_type} failed")
        # Readiness é o sinal de tráfego; sem ela fresca, unknown.
        if states["readiness"] == "unknown":
            state = "unknown"
        elif "unavailable" in states.values():
            state = "unavailable"
        elif "degraded" in states.values():
            state = "degraded"
        elif states["readiness"] == "healthy":
            state = "healthy"
        else:
            state = "unknown"
        return {"component": component, "state": state, "checks": states,
                "reasons": reasons}

    def health(self, now=None):
        now = parse_time(now) if now else datetime.now(timezone.utc)
        components = [self._component_state(c, now) for c in COMPONENTS]
        known = [c for c in components if c["state"] != "unknown"]
        coverage = len(known) / len(COMPONENTS)
        if coverage < self.config.min_coverage:
            overall = "insufficient data"
        elif any(c["state"] == "unavailable" for c in components):
            overall = "unavailable"
        elif any(c["state"] == "degraded" for c in components):
            overall = "degraded"
        elif any(c["state"] == "unknown" for c in components):
            overall = "unknown"
        else:
            overall = "healthy"
        return {"status": overall, "coverage": round(coverage, 4),
                "components": components, "cost_usd": 0.0,
                "disclaimer": DISCLAIMER}

    def readiness(self, now=None):
        """Gate fail-closed: pronto só com todos os componentes healthy
        e cobertura completa de readiness fresca."""
        health = self.health(now)
        blockers = [f"{c['component']}: {c['state']}" for c in health["components"]
                    if c["state"] != "healthy"]
        ready = health["status"] == "healthy" and not blockers
        return {"ready": ready,
                "status": "ready" if ready else
                          ("insufficient data" if health["status"] == "insufficient data"
                           else "not_ready"),
                "blockers": blockers, "health": health["status"],
                "coverage": health["coverage"], "cost_usd": 0.0}

    # -- métricas e thresholds ------------------------------------------
    def metrics(self):
        if not self.samples:
            return {"status": "insufficient data", "samples": 0, "cost_usd": 0.0}
        totals = {}
        for field in METRIC_FIELDS:
            values = [float(s[field]) for s in self.samples if s.get(field) is not None]
            if not values:
                continue
            if field in ("latency_p95_ms", "cpu_percent", "memory_percent",
                         "storage_percent", "active_executions"):
                totals[f"max_declared_{field}"] = max(values)
            elif field == "uptime_seconds":
                totals["latest_declared_uptime_seconds"] = values[-1]
            else:
                totals[field] = sum(values)
        requests, errors = totals.get("requests"), totals.get("errors")
        if requests:
            totals["error_rate"] = round((errors or 0) / requests, 6)
            totals["success_rate"] = round(1 - totals["error_rate"], 6)
        return {"status": "ok", "samples": len(self.samples),
                "metrics": totals, "cost_usd": 0.0}

    def alerts(self, now=None):
        """Findings de threshold — nenhuma notificação é enviada."""
        metrics = self.metrics()
        findings = []
        for t in self.thresholds:
            if t.get("critical") is not None and not t.get("runbook_link"):
                findings.append({"severity": "warning", "metric": t["metric"],
                                 "finding": "critical threshold without runbook_link"})
            if metrics["status"] != "ok":
                continue
            value = metrics["metrics"].get(t["metric"],
                    metrics["metrics"].get(f"max_declared_{t['metric']}"))
            if value is None:
                findings.append({"severity": "warning", "metric": t["metric"],
                                 "finding": "insufficient data for threshold"})
                continue
            for severity in ("critical", "warning"):
                limit = t.get(severity)
                if limit is None:
                    continue
                breached = value > float(limit) if t["direction"] == "above" \
                    else value < float(limit)
                if breached:
                    findings.append({"severity": severity, "metric": t["metric"],
                                     "value": value, "threshold": float(limit),
                                     "runbook_link": t.get("runbook_link")})
                    break
        health = self.health(now)
        for c in health["components"]:
            if c["state"] == "unavailable":
                findings.append({"severity": "critical", "component": c["component"],
                                 "finding": "component unavailable",
                                 "reasons": c["reasons"]})
            elif c["state"] == "degraded":
                findings.append({"severity": "warning", "component": c["component"],
                                 "finding": "component degraded",
                                 "reasons": c["reasons"]})
        return {"status": "ok" if self.thresholds or self.observations
                else "insufficient data",
                "findings": findings, "notifications_sent": 0, "cost_usd": 0.0}

    # -- classificação e dashboard --------------------------------------
    @staticmethod
    def classify_incident(payload):
        """Severidade determinística só de impacto declarado."""
        from .models import reject_secret_fields
        reject_secret_fields(payload)
        if payload.get("data_loss") or payload.get("security_incident"):
            return {"severity": "SEV-1", "basis": "declared data loss/security"}
        pct = payload.get("users_affected_percent")
        critical_down = bool(payload.get("critical_component_unavailable"))
        if pct is None and not critical_down and not payload.get("degraded"):
            return {"severity": "insufficient data",
                    "basis": "no declared impact"}
        if critical_down or (pct is not None and float(pct) >= 50):
            return {"severity": "SEV-2", "basis": "declared critical impact"}
        if payload.get("degraded") or (pct is not None and float(pct) >= 10):
            return {"severity": "SEV-3", "basis": "declared degradation"}
        return {"severity": "SEV-4", "basis": "declared minor impact"}

    def dashboard(self, now=None):
        health = self.health(now)
        return {"status": health["status"], "readiness": self.readiness(now),
                "health": health, "metrics": self.metrics(),
                "alerts": self.alerts(now),
                "checks_declared": len(self.checks),
                "verifications": len(self.verifications),
                "verifications_passed": sum(1 for v in self.verifications
                                             if v.get("result") == "pass"),
                "cost_usd": 0.0, "disclaimer": DISCLAIMER}
