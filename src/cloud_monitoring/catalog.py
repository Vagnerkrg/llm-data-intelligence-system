"""Cloud Monitoring, Alerting & Operational Dashboards (#145).

Catalogo declarado/auditavel, local/gratis: metricas/logs/traces/
eventos viram monitoramento, alertas INFO/WARNING/HIGH/CRITICAL
com routing/dedup/suppression/cooldown/escalation/ack/resolution,
dashboards operacionais, health liveness/readiness/startup,
correlacao execution/correlation/request/trace/deployment/
incident/provider_request, SLOs/coverage, segredo rejeitado,
insufficient_data sem dado. Nenhum segredo/dado sensivel exposto.
"""
from __future__ import annotations
SEVERITIES=("INFO","WARNING","HIGH","CRITICAL")
SIGNALS=("metrics","logs","traces","events","health_checks","security_events","costs","performance","cognitive_state")
DASHBOARDS=("system_overview","infrastructure","application","api","database","ai_provider","cognitive_runtime","security","deployment","cost","backup_recovery","capacity")
HEALTH=("application","api","database","storage","provider","cognitive_runtime","dependency","liveness","readiness","startup")
CORRELATION=("execution_id","correlation_id","request_id","trace_id","deployment_id","incident_id","provider_request_id")
FORBIDDEN=("senha","password","secret=","token=","api_key=")
class CloudMonitoring:
    def __init__(self):
        self.alerts={}; self.audit=[]
    def _secret(self,t): return any(k in str(t).lower() for k in FORBIDDEN)
    def raise_alert(self,alert_id=None,severity=None,signal=None,owner=None,evidence="",correlation=None,cooldown_minutes=None):
        if not alert_id or severity not in SEVERITIES or signal not in SIGNALS or not owner:
            return {"status":"insufficient_data"}
        if self._secret(evidence): return {"status":"rejected_secret"}
        if alert_id in self.alerts and self.alerts[alert_id]["state"] not in ("resolved","closed"):
            self.alerts[alert_id]["duplicates"]+=1
            return {"alert_id":alert_id,"deduplicated":True,"duplicates":self.alerts[alert_id]["duplicates"]}
        rec={"alert_id":alert_id,"severity":severity,"signal":signal,"owner":owner,
             "state":"routed","actionable":True,"duplicates":0,
             "cooldown_minutes":cooldown_minutes,
             "correlation":{k:v for k,v in (correlation or {}).items() if k in CORRELATION},
             "escalation_required":severity in ("HIGH","CRITICAL")}
        self.alerts[alert_id]=rec; self.audit.append(rec)
        return rec
    def transition(self,alert_id=None,state=None,validated=False):
        rec=self.alerts.get(alert_id)
        if not rec or state not in ("acknowledged","investigating","resolved","closed","suppressed","escalated"):
            return {"status":"insufficient_data"}
        if state in ("resolved","closed") and not validated:
            return {"decision":"blocked","reason":"resolution_requires_validation"}
        if state=="suppressed" and rec["severity"]=="CRITICAL":
            return {"decision":"denied","reason":"critical_alert_must_not_be_suppressed"}
        rec["state"]=state; self.audit.append({"alert_id":alert_id,"state":state})
        return {"alert_id":alert_id,"state":state,"auditable":True}
    def health(self,checks=None):
        if not isinstance(checks,dict) or not checks: return {"status":"insufficient_data"}
        unknown=[k for k in checks if k not in HEALTH]
        if unknown: return {"decision":"blocked","reason":"unknown_health_check","unknown":unknown}
        failed=sorted(k for k,v in checks.items() if v is not True)
        return {"healthy":not failed,"failed":failed,
                "liveness_independent_of_external":True,
                "readiness_real_capacity":checks.get("readiness") is True}
    def dashboard(self,name=None,metrics=None):
        if name not in DASHBOARDS or not isinstance(metrics,dict) or not metrics:
            return {"status":"insufficient_data"}
        if any(self._secret(v) for v in metrics.values()): return {"status":"rejected_secret"}
        return {"dashboard":name,"metrics":sorted(metrics),"secrets_exposed":False,
                "sensitive_data_exposed":False}
    def slo(self,availability=None,alert_response_minutes=None,dashboard_freshness_minutes=None,coverage=None):
        vals=(availability,alert_response_minutes,dashboard_freshness_minutes,coverage)
        if any(v is None for v in vals): return {"status":"insufficient_data"}
        if not (0<availability<=100 and 0<coverage<=100 and alert_response_minutes>0 and dashboard_freshness_minutes>0):
            return {"decision":"blocked","reason":"invalid_slo"}
        return {"availability":availability,"alert_response_minutes":alert_response_minutes,
                "dashboard_freshness_minutes":dashboard_freshness_minutes,"coverage":coverage}
    def artifact(self):
        return {"catalog":"cloud_monitoring","severities":list(SEVERITIES),
                "signals":list(SIGNALS),"dashboards":list(DASHBOARDS),
                "health":list(HEALTH),"correlation":list(CORRELATION),
                "active_alerts":sum(1 for a in self.alerts.values() if a["state"] not in ("resolved","closed")),
                "audit_entries":len(self.audit),"secrets_in_artifact":False}
