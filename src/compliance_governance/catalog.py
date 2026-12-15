"""Compliance, Audit & Governance (#139).

Catalogo declarado/auditavel: evento de auditoria com actor,
servico, acao, recurso, resultado, timestamp e correlacao;
politica valida/nega com violacao observavel; checks de
compliance por area; retencao e integridade por hash encadeado;
governanca de IA/ferramentas/evolucao com human oversight;
segredo rejeitado; insufficient_data sem dado. Nenhuma acao
real executada por este catalogo.
"""
from __future__ import annotations
import hashlib, json

AREAS=("infrastructure","configuration","security","access","deployment","data")
CHANGES=("infrastructure","application","configuration","database","security","emergency")
REVIEWS=("privileged_access","service_account","iam","secret_access","production_access")
AI_GOVERNANCE=("cognitive_action","tool","autonomous_evolution","adaptation","model_usage","external_provider","human_oversight")
FORBIDDEN=("senha","password","secret","token","api_key")
RETENTION_DAYS={"audit":365,"evidence":365,"policy_violation":365}

class ComplianceGovernance:
    def __init__(self):
        self.events=[]; self.violations=[]; self.checks={}
    def _hash(self,event):
        prev=self.events[-1]["hash"] if self.events else "genesis"
        payload=json.dumps(event,sort_keys=True,default=str)
        return hashlib.sha256((prev+payload).encode()).hexdigest()
    def record(self,actor,service,action,resource,result,timestamp=None,correlation_id="",execution_id="",evidence=""):
        if not all(str(x or "").strip() for x in (actor,service,action,resource,result)) or timestamp is None:
            return {"status":"insufficient_data"}
        if any(k in str(evidence).lower() for k in FORBIDDEN):
            return {"status":"rejected_secret"}
        event={"actor":actor,"service":service,"action":action,"resource":resource,"result":result,"timestamp":timestamp,"correlation_id":correlation_id,"execution_id":execution_id}
        event["hash"]=self._hash(event); self.events.append(event)
        return {"recorded":True,"hash":event["hash"]}
    def evaluate_policy(self,action,allowed,actor="",reason=""):
        if not str(action or "").strip():
            return {"status":"insufficient_data"}
        decision="allowed" if allowed else "denied"
        if not allowed:
            v={"action":action,"actor":actor,"reason":reason or "policy_violation","alert":True}
            self.violations.append(v)
            self.record(actor or "system","governance","policy_violation",action,"denied",timestamp=len(self.events)+1,evidence="")
            return {"decision":decision,"violation":v}
        return {"decision":decision}
    def compliance_check(self,area,passed,evidence=""):
        if area not in AREAS:
            return {"status":"insufficient_data"}
        if any(k in str(evidence).lower() for k in FORBIDDEN):
            return {"status":"rejected_secret"}
        self.checks[area]=bool(passed)
        return {"area":area,"passed":bool(passed),"missing":[a for a in AREAS if a not in self.checks]}
    def verify_integrity(self):
        prev="genesis"
        for e in self.events:
            copy={k:v for k,v in e.items() if k!="hash"}
            expected=hashlib.sha256((prev+json.dumps(copy,sort_keys=True,default=str)).encode()).hexdigest()
            if expected!=e["hash"]:
                return {"valid":False}
            prev=e["hash"]
        return {"valid":True,"events":len(self.events)}
    def query(self,actor=None,action=None):
        rows=[e for e in self.events if (actor is None or e["actor"]==actor) and (action is None or e["action"]==action)]
        return {"events":rows,"count":len(rows)} if rows else {"status":"insufficient_data","events":[]}
    def artifact(self):
        return {"catalog":"compliance_governance","areas":list(AREAS),"changes":list(CHANGES),"reviews":list(REVIEWS),"ai_governance":list(AI_GOVERNANCE),"retention_days":dict(RETENTION_DAYS),"events":len(self.events),"violations":len(self.violations),"checks":dict(self.checks),"secrets_in_artifact":False}
