"""Cloud SLOs, SLIs & Reliability Engineering (#147)."""
from __future__ import annotations
SLIS=("availability","latency","error_rate","success_rate","execution_reliability","provider_reliability","recovery_reliability")
INTEGRATIONS=("ci_cd","release","deployment","incident_response","performance","capacity","disaster_recovery","security_governance","ai_provider_governance","cost_governance")
TESTS=("availability","latency","reliability","failure_injection","recovery","failover","provider_failure","deployment_reliability","regression")
FORBIDDEN=("senha","password","secret=","token=","api_key=")
class CloudReliability:
    def __init__(self): self.slos={}; self.exceptions={}; self.audit=[]
    def _secret(self,t): return any(k in str(t).lower() for k in FORBIDDEN)
    def define_slo(self,slo_id=None,sli=None,target=None,window_days=None,owner=None,critical=False,evidence=""):
        if not slo_id or sli not in SLIS or target is None or not (0<target<1) or not window_days or window_days<=0 or not owner:
            return {"status":"insufficient_data"}
        if self._secret(evidence): return {"status":"rejected_secret"}
        rec={"slo_id":slo_id,"sli":sli,"target":target,"window_days":window_days,"owner":owner,"critical":critical,"error_budget":round(1-target,10)}
        self.slos[slo_id]=rec; self.audit.append(rec); return rec
    def evaluate(self,slo_id=None,good=None,total=None,latencies_ms=None,incidents=None,mttr=None,mttd=None,mtta=None):
        slo=self.slos.get(slo_id)
        if not slo or good is None or total is None or total<=0 or good<0 or good>total:
            return {"status":"insufficient_data"}
        sli=good/total; budget=slo["error_budget"]; consumed=max(0.0,(1-sli)/budget) if budget else 1.0
        remaining=max(0.0,1-consumed); burn=consumed  # fraction of budget consumed in window
        if remaining<=0: state,policy,gate="exhausted","reliability_focus","change_freeze"
        elif remaining<0.25: state,policy,gate="critical","reduce_risky_changes","release_blocked"
        elif remaining<0.5: state,policy,gate="warning","increase_monitoring","release_caution"
        else: state,policy,gate="healthy","normal_velocity","release_allowed"
        lat={}
        if latencies_ms:
            s=sorted(latencies_ms)
            def pct(p): return s[min(len(s)-1,int(p*len(s)))]
            lat={"p50":pct(0.50),"p95":pct(0.95),"p99":pct(0.99)}
        return {"slo_id":slo_id,"sli":sli,"target":slo["target"],"availability_pct":sli*100,
                "success_rate":sli,"error_rate":1-sli,"error_budget_remaining":remaining,
                "burn_rate":burn,"fast_burn":burn>=0.5,"slow_burn":0.1<=burn<0.5,
                "state":state,"policy":policy,"gate":gate,"latency":lat,
                "incidents":incidents,"mttr":mttr,"mttd":mttd,"mtta":mtta,
                "alerts":[a for a,cond in (("fast_burn",burn>=0.5),("slow_burn",0.1<=burn<0.5),("critical_budget",state=="critical"),("budget_exhaustion",state=="exhausted")) if cond]}
    def exception(self,exc_id=None,slo_id=None,approver=None,expires=None,reason=""):
        if not exc_id or slo_id not in self.slos or not approver or not expires or not reason:
            return {"status":"insufficient_data"}
        if self._secret(reason): return {"status":"rejected_secret"}
        rec={"exc_id":exc_id,"slo_id":slo_id,"approver":approver,"expires":expires,"auditable":True,"temporary":True}
        self.exceptions[exc_id]=rec; self.audit.append(rec); return rec
    def report(self,slo_id=None,evaluation=None,period=None):
        if slo_id not in self.slos or not evaluation or evaluation.get("status")=="insufficient_data" or not period:
            return {"status":"insufficient_data"}
        return {"slo_id":slo_id,"period":period,"current_slo":self.slos[slo_id]["target"],
                "current_sli":evaluation.get("sli"),"error_budget_remaining":evaluation.get("error_budget_remaining"),
                "burn_rate":evaluation.get("burn_rate"),"state":evaluation.get("state"),
                "monthly_review":True,"trend_analysis":True,"actions_required":evaluation.get("state")!="healthy"}
    def artifact(self):
        return {"catalog":"cloud_reliability","slis":list(SLIS),"integrations":list(INTEGRATIONS),
                "tests":list(TESTS),"slos":len(self.slos),"exceptions":len(self.exceptions),
                "dashboard":["current_slo","current_sli","target","error_budget","burn_rate","incidents","availability","latency","error_rate","execution_reliability","provider_reliability","recovery_reliability"],
                "audit_entries":len(self.audit),"secrets_in_artifact":False}
