from .config import CloudArchitectureConfig
from .models import ArchitectureDecision, STRATEGIES, COMPONENTS, ENVIRONMENTS, reject_secrets
from .store import JsonlStore

class CloudArchitecturePlatform:
    """Declared architecture decisions only. Nothing is provisioned or deployed."""
    def __init__(self,config=None,store=None):
        self.config=config or CloudArchitectureConfig()
        self.store=store or JsonlStore(self.config.store_path)
        self.decisions={}
        for rec in self.store.load():
            if rec.get("kind")=="decision":
                d=ArchitectureDecision.from_dict(rec["decision"]); self.decisions[d.decision_id]=d
    def register_decision(self,payload):
        reject_secrets(payload)
        d=ArchitectureDecision.from_dict(payload)
        existing=self.decisions.get(d.decision_id)
        if existing and existing.status=="accepted" and d.status!="superseded":
            raise ValueError("accepted decision is immutable; supersede it with a new decision")
        if d.supersedes:
            old=self.decisions.get(d.supersedes)
            if not old: raise ValueError(f"supersedes unknown decision: {d.supersedes}")
            old.status="superseded"
            self.store.append({"kind":"decision","decision":old.to_dict()})
        self.decisions[d.decision_id]=d
        self.store.append({"kind":"decision","decision":d.to_dict()})
        return d.to_dict()
    def completeness(self):
        accepted={d.strategy for d in self.decisions.values() if d.status=="accepted"}
        missing=[s for s in STRATEGIES if s not in accepted]
        coverage=len(accepted)/len(STRATEGIES) if STRATEGIES else 0.0
        if not self.decisions:
            return {"status":"insufficient data","coverage":0.0,"missing_strategies":missing,"accepted":0}
        status="complete" if coverage>=self.config.min_strategy_coverage else "incomplete"
        return {"status":status,"coverage":round(coverage,4),"missing_strategies":missing,"accepted":len(accepted)}
    def gate(self):
        c=self.completeness()
        return {"allowed":c["status"]=="complete","reason":c["status"],"missing_strategies":c["missing_strategies"],"cost":0.0}
    def summary(self):
        by_status={}
        for d in self.decisions.values(): by_status[d.status]=by_status.get(d.status,0)+1
        return {"decisions":len(self.decisions),"by_status":by_status,
                "components":list(COMPONENTS),"environments":list(ENVIRONMENTS),
                "completeness":self.completeness(),"cost":0.0,
                "note":"declared decisions only; no provider is provisioned"}
