"""Facade: validate declared local Compose environments (issue #122)."""
from __future__ import annotations
from .config import ComposeConfig
from .models import analyze_compose_text, validate_spec
from .store import ComposeStore
class ComposeLocalPlatform:
    def __init__(self,config=None,store=None):
        self.config=config or ComposeConfig()
        self.store=store or ComposeStore(self.config.store_path)
        self.store.replay()
    def validate(self,payload):
        payload=payload or {}; spec=payload.get("spec"); text=payload.get("compose_text")
        findings=[]
        if spec is not None: findings+=validate_spec(spec,self.config)
        if text is not None: findings+=analyze_compose_text(text)
        if spec is None and text is None:
            result={"status":"insufficient data","verdict":"blocked","findings":[],
                    "services":[],"published_ports":None,"cost":0.0,
                    "note":"no compose declaration supplied; nothing was run or measured"}
            self.store.append({"kind":"validate","status":result["status"]}); return result
        errors=[x for x in findings if x["level"]=="error"]
        services=sorted((spec or {}).get("services") or {})
        published=sum(len((s or {}).get("ports") or []) for s in ((spec or {}).get("services") or {}).values()) if spec else None
        result={"status":"valid" if not errors else "invalid",
                "verdict":"ready" if not errors else "blocked",
                "findings":findings,"services":services,
                "published_ports":published,"cost":0.0,
                "note":"declared-spec validation only; Docker was not run"}
        self.store.append({"kind":"validate","status":result["status"],"services":services})
        return result
    def dashboard(self):
        last=self.store.events[-1] if self.store.events else None
        return {"status":last["status"] if last else "insufficient data",
                "validations":len(self.store.events),"cost":0.0}
