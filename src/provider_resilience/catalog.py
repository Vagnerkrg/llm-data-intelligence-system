"""Cloud AI/LLM Provider Resilience & Governance (#140).

Catalogo declarado/auditavel: router primary/secondary/fallback,
health, timeout/retry/backoff/limites, circuit breaker
closed/open/half-open com cooldown, rate limit, failover que nao
mascara incidente, classificacao de erro, correlacao, metricas
latencia/erro/disponibilidade/tokens/custo, allowlist e governanca
de modelo (versao/deprecacao/upgrade/rollback/mudanca), budget e
alertas de custo, seguranca/dados sensiveis sem envio sem
autorizacao, dashboards/alertas declarados, segredo rejeitado,
insufficient_data sem dado. Nenhuma chamada real a provider.
"""
from __future__ import annotations

ERRORS=("timeout","rate_limit","unavailable","auth","invalid_model","quality_degradation","cost_limit","unknown")
ALERTS=("availability","latency","error_rate","rate_limit","cost","token_usage","model_failure","degradation")
DASHBOARDS=("health","cost","usage","error")
FORBIDDEN=("senha","password","secret","token=","api_key")

class ProviderResilience:
    def __init__(self,allowed_providers=(),allowed_models=(),failure_threshold=3,cooldown_seconds=60,max_retries=2,budget=None):
        self.allowed_providers=tuple(allowed_providers); self.allowed_models=tuple(allowed_models)
        self.failure_threshold=failure_threshold; self.cooldown_seconds=cooldown_seconds
        self.max_retries=max_retries; self.budget=budget
        self.state="closed"; self.failures=0; self.opened_at=None; self.events=[]; self.spent=0.0
    def _secret(self,text): return any(k in str(text).lower() for k in FORBIDDEN)
    def authorize(self,provider,model,sensitive=False,external_authorized=False,evidence=""):
        if not provider or not model: return {"status":"insufficient_data"}
        if self._secret(evidence): return {"status":"rejected_secret"}
        if self.allowed_providers and provider not in self.allowed_providers: return {"decision":"denied","reason":"provider_not_allowed","audit":True}
        if self.allowed_models and model not in self.allowed_models: return {"decision":"denied","reason":"model_not_allowed","audit":True}
        if sensitive and not external_authorized: return {"decision":"denied","reason":"sensitive_data_not_authorized","audit":True}
        return {"decision":"allowed","audit":True}
    def route(self,primary,secondary=None,fallback=None,healthy=None):
        if not primary or healthy is None: return {"status":"insufficient_data"}
        if self.state=="open": return {"provider":fallback or secondary,"circuit":"open","incident_visible":True} if (fallback or secondary) else {"status":"insufficient_data","circuit":"open"}
        if healthy: return {"provider":primary,"circuit":self.state}
        chosen=secondary or fallback
        return {"provider":chosen,"failover":True,"incident_visible":True} if chosen else {"status":"insufficient_data","failover":False}
    def record_result(self,success,now=None,error=None,latency_ms=None,tokens=None,cost=None,correlation_id="",execution_id=""):
        if now is None: return {"status":"insufficient_data"}
        if error is not None and error not in ERRORS: return {"status":"insufficient_data"}
        if cost is not None: self.spent+=float(cost)
        event={"success":bool(success),"timestamp":now,"error":error,"latency_ms":latency_ms,"tokens":tokens,"cost":cost,"correlation_id":correlation_id,"execution_id":execution_id}
        self.events.append(event)
        if success:
            self.failures=0; self.state="closed"; self.opened_at=None
        else:
            self.failures+=1
            if self.failures>=self.failure_threshold: self.state="open"; self.opened_at=now
        budget_alert=bool(self.budget is not None and self.spent>self.budget)
        return {"circuit":self.state,"failures":self.failures,"budget_alert":budget_alert,"spent":self.spent}
    def maybe_half_open(self,now=None):
        if now is None: return {"status":"insufficient_data"}
        if self.state=="open" and self.opened_at is not None and now-self.opened_at>=self.cooldown_seconds:
            self.state="half_open"; return {"circuit":"half_open","health_test_required":True}
        return {"circuit":self.state}
    def retry_plan(self,attempt):
        if attempt is None or attempt<0: return {"status":"insufficient_data"}
        if attempt>=self.max_retries: return {"retry":False,"reason":"retry_limit"}
        return {"retry":True,"backoff_seconds":2**attempt,"attempt":attempt+1}
    def model_change(self,current,new,approved=False,rollback_to=None):
        if not current or not new: return {"status":"insufficient_data"}
        if self.allowed_models and new not in self.allowed_models: return {"decision":"denied","reason":"model_not_allowed"}
        if not approved: return {"decision":"denied","reason":"approval_required","rollback_to":rollback_to}
        return {"decision":"allowed","from":current,"to":new,"rollback_to":rollback_to or current,"audit":True}
    def metrics(self):
        if not self.events: return {"status":"insufficient_data"}
        total=len(self.events); ok=sum(1 for e in self.events if e["success"])
        return {"requests":total,"availability":ok/total,"error_rate":1-ok/total,
                "tokens":sum(e["tokens"] or 0 for e in self.events),"cost":self.spent,
                "latency_ms":[e["latency_ms"] for e in self.events if e["latency_ms"] is not None]}
    def artifact(self):
        return {"catalog":"provider_resilience","errors":list(ERRORS),"alerts":list(ALERTS),
                "dashboards":list(DASHBOARDS),"circuit":self.state,"max_retries":self.max_retries,
                "cooldown_seconds":self.cooldown_seconds,"events":len(self.events),"secrets_in_artifact":False}
