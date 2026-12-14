from .config import ContainerRuntimeConfig
from .models import validate_contract, verdict, analyze_dockerfile, analyze_compose, _now, _reject_secrets
from .store import JsonlStore

class ContainerRuntimePlatform:
    """Declared-contract validation only; cost 0.0, provider-neutral."""
    def __init__(self,config=None):
        self.config=config or ContainerRuntimeConfig.from_env()
        self.store=JsonlStore(self.config.store_path)
    def validate(self,payload):
        if not isinstance(payload,dict): raise ValueError("payload must be an object")
        for field in ("service","environment","declared_by"):
            if not payload.get(field): raise ValueError(f"{field} is required (declared, never assumed)")
        findings=validate_contract(payload,self.config)
        record={"kind":"contract_validation","at":_now(),"service":payload["service"],
                "environment":payload["environment"],"declared_by":payload["declared_by"],
                "findings":findings,"verdict":verdict(findings),"cost":0.0}
        self.store.append(record)
        return record
    def analyze(self,payload):
        _reject_secrets(payload)
        findings=[]
        if payload.get("dockerfile_text"): findings+=analyze_dockerfile(str(payload["dockerfile_text"]))
        if payload.get("compose_text"): findings+=analyze_compose(str(payload["compose_text"]))
        if not findings: return {"verdict":"insufficient data","findings":[],"cost":0.0}
        record={"kind":"static_analysis","at":_now(),"findings":findings,
                "verdict":verdict(findings),"cost":0.0}
        self.store.append(record)
        return record
    def summary(self):
        records=self.store.load()
        if not records: return {"status":"insufficient data","validations":0,"cost":0.0}
        last=records[-1]
        return {"status":"ok","validations":len(records),"last_verdict":last.get("verdict"),
                "last_at":last.get("at"),"cost":0.0}
    def gate(self):
        records=[r for r in self.store.load() if r.get("kind")=="contract_validation"]
        if not records: return {"gate":"blocked","reason":"insufficient data: no contract validated","cost":0.0}
        last=records[-1]
        if last["verdict"]!="compliant":
            return {"gate":"blocked","reason":f"last contract verdict: {last['verdict']}","cost":0.0}
        return {"gate":"allowed","reason":"last declared contract is compliant","cost":0.0}
