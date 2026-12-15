"""Cloud Incident Response & Operational Runbooks (#146)."""
from __future__ import annotations
SEVERITIES=("SEV1","SEV2","SEV3","SEV4")
LIFECYCLE=("signal","detection","created","triage","severity","assignment","investigation","containment","mitigation","recovery","validation","resolution","post_incident_review","corrective_actions","knowledge")
RUNBOOKS=("infrastructure","application","api","database","storage","network","ai_provider","cognitive_runtime","security","data_corruption","deployment","rollback","backup","restore","disaster_recovery","cost_anomaly","capacity_saturation","configuration_drift","secret_compromise","authentication","authorization")
TEMPLATES=("declaration","update","mitigation","recovery","resolution","post_incident_summary")
ROLES=("incident_commander","technical_lead","communications_owner","security_lead","operations_lead","subject_matter_expert","on_call","service_owner")
FORBIDDEN=("senha","password","secret=","token=","api_key=")
class CloudIncidentResponse:
    def __init__(self): self.incidents={}; self.audit=[]
    def _secret(self,t): return any(k in str(t).lower() for k in FORBIDDEN)
    def declare(self,incident_id=None,severity=None,runbook=None,owner=None,evidence="",provider_request_id=None,roles=None):
        if not incident_id or severity not in SEVERITIES or runbook not in RUNBOOKS or not owner:
            return {"status":"insufficient_data"}
        if self._secret(evidence): return {"status":"rejected_secret"}
        if incident_id in self.incidents: return {"incident_id":incident_id,"deduplicated":True}
        rec={"incident_id":incident_id,"severity":severity,"runbook":runbook,"owner":owner,
             "state":"created","timeline":["detection","alert"],
             "escalation_required":severity in ("SEV1","SEV2"),
             "special_handling":runbook in ("security","data_corruption","secret_compromise"),
             "provider_request_id":provider_request_id,
             "roles":{k:v for k,v in (roles or {}).items() if k in ROLES}}
        self.incidents[incident_id]=rec; self.audit.append(rec); return rec
    def transition(self,incident_id=None,state=None,validated=False,template=None):
        rec=self.incidents.get(incident_id)
        if not rec or state not in LIFECYCLE: return {"status":"insufficient_data"}
        if template is not None and template not in TEMPLATES: return {"status":"insufficient_data"}
        cur=LIFECYCLE.index(rec["state"]); nxt=LIFECYCLE.index(state)
        if nxt!=cur+1: return {"decision":"blocked","reason":"lifecycle_order"}
        if state=="resolution" and not validated: return {"decision":"blocked","reason":"resolution_requires_validation"}
        rec["state"]=state; rec["timeline"].append(state)
        self.audit.append({"incident_id":incident_id,"state":state,"template":template})
        return {"incident_id":incident_id,"state":state,"auditable":True}
    def assess(self,impact=None,scope=None,blast_radius=None,customer=None,security=None,data_integrity=None,dependencies=None):
        vals=(impact,scope,blast_radius,customer,security,data_integrity,dependencies)
        if any(v is None for v in vals): return {"status":"insufficient_data"}
        if any(self._secret(v) for v in vals): return {"status":"rejected_secret"}
        return {"impact":impact,"scope":scope,"blast_radius":blast_radius,"customer":customer,
                "security":security,"data_integrity":data_integrity,"dependencies":dependencies}
    def review(self,incident_id=None,root_cause=None,actions=None):
        rec=self.incidents.get(incident_id)
        if not rec or not root_cause or not actions: return {"status":"insufficient_data"}
        if rec["state"] not in ("post_incident_review","corrective_actions","knowledge"):
            return {"decision":"blocked","reason":"review_after_resolution"}
        if any(not a.get("owner") or not a.get("deadline") for a in actions):
            return {"decision":"blocked","reason":"action_owner_deadline_required"}
        return {"incident_id":incident_id,"root_cause":root_cause,"actions":len(actions),
                "blameless":True,"knowledge_base":True}
    def metrics(self,count=None,mtta=None,mttr=None,mttd=None,false_alerts=None,sla_breaches=None):
        vals=(count,mtta,mttr,mttd,false_alerts,sla_breaches)
        if any(v is None or v<0 for v in vals): return {"status":"insufficient_data"}
        return {"count":count,"mtta":mtta,"mttr":mttr,"mttd":mttd,
                "false_alerts":false_alerts,"sla_breaches":sla_breaches}
    def artifact(self):
        return {"catalog":"cloud_incident_response","severities":list(SEVERITIES),
                "lifecycle":list(LIFECYCLE),"runbooks":list(RUNBOOKS),
                "templates":list(TEMPLATES),"roles":list(ROLES),
                "active_incidents":sum(1 for r in self.incidents.values() if r["state"]!="knowledge"),
                "audit_entries":len(self.audit),"secrets_in_artifact":False}
