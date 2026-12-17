"""Declared-evidence gate for UI Error & Loading States (#111).
Ready only with fresh independently approved evidence and declared
#102/#103/#105-#110/V1.29/V1.30 compatibility. Empty means
"insufficient data"; ready does not prove a live backend returns
every state safely."""
from __future__ import annotations
from datetime import datetime,timedelta,timezone
from .catalog import ALL_TOPICS,REQUIRED_TOPICS,VIEW_STATES
from .config import UiStatesConfig
from .store import JsonlStore,reject_secret_fields
DISCLAIMER=("ready means a fresh approved declaration maps every UI-state topic to evidence and declares #102/#103/#105-#110/V1.29/V1.30 compatibility; it does not prove every live view renders every state accessibly")
VALIDATIONS=("validated_issue_102","validated_issue_103","validated_issue_105","validated_issue_106","validated_issue_107","validated_issue_108","validated_issue_109","validated_issue_110","validated_v1_29_contract","validated_v1_30_security")
def _parse(value):
    if not value:return None
    try:parsed=datetime.fromisoformat(str(value).replace("Z","+00:00"))
    except ValueError:return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
class UiStatesPlatform:
    def __init__(self,config=None,store=None):
        self.config=config or UiStatesConfig();self.store=store or JsonlStore(self.config.store_path)
        records=[r for r in self.store.records if r.get("kind")=="ui_states_declaration"];self._declaration=records[-1] if records else None
    def declare(self,payload):
        if not isinstance(payload,dict):raise ValueError("declaration must be a mapping")
        topics=payload.get("topics") or {};reject_secret_fields({k:v for k,v in payload.items() if k!="topics"})
        if isinstance(topics,dict):reject_secret_fields(list(topics.values()))
        if not isinstance(topics,dict):raise ValueError("topics must map topic -> evidence reference")
        unknown=sorted(set(topics)-set(ALL_TOPICS))
        if unknown:raise ValueError(f"unknown topics: {unknown}")
        for topic,ref in topics.items():
            if not isinstance(ref,str) or not ref.strip():raise ValueError(f"topic {topic} needs an evidence ref")
            if "://" in ref and not ref.startswith("https://"):raise ValueError(f"topic {topic} ref must be https or path")
        record={"kind":"ui_states_declaration","declared_by":payload.get("declared_by"),"approved_by":payload.get("approved_by"),"declared_at":payload.get("declared_at"),"validations":{n:payload.get(n) is True for n in VALIDATIONS},"topics":[{"topic":n,"evidence_ref":topics[n]} for n in ALL_TOPICS if n in topics]}
        reject_secret_fields(record);self.store.append(record);self._declaration=record;return self.gate()
    def gate(self,now=None):
        now=now or datetime.now(timezone.utc)
        if not self._declaration:return {"ready":False,"status":"insufficient data","blockers":["no declaration"],"disclaimer":DISCLAIMER,"cost":0.0}
        d=self._declaration;covered={i["topic"] for i in d.get("topics",[])};blockers=[];missing=[t for t in ALL_TOPICS if t not in covered]
        if missing:blockers.append(f"missing topics: {missing}")
        for n in VALIDATIONS:
            if not (d.get("validations") or {}).get(n):blockers.append(f"validation not declared: {n}")
        if not d.get("declared_by") or not d.get("approved_by") or d.get("declared_by")==d.get("approved_by"):blockers.append("independent approval required")
        at=_parse(d.get("declared_at"))
        if at is None:blockers.append("declared_at required")
        elif at>now or now-at>timedelta(days=self.config.declaration_max_age_days):blockers.append("declaration stale or in the future")
        return {"ready":not blockers,"status":"ready" if not blockers else "blocked","blockers":blockers,"covered":len(covered&set(ALL_TOPICS)),"required":len(ALL_TOPICS),"disclaimer":DISCLAIMER,"cost":0.0}
    def summary(self):return {"gate":self.gate(),"areas":{a:list(t) for a,t in REQUIRED_TOPICS.items()},"view_states":list(VIEW_STATES),"cost":0.0}
