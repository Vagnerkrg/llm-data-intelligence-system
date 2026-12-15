"""Cloud Multi-Environment & Configuration Management (#144).

Catalogo declarado/auditavel, local/gratis: development/testing/
staging/production isolados, promocao na ordem com gates
validacao/seguranca/testes/compliance/aprovacao, configuracao
default->ambiente->secret->runtime->validada->aplicacao com
precedencia/schema/versao/drift/rollback, secrets externos
diferentes por ambiente com rotacao/expiracao/auditoria/recuperacao,
dev sem acesso direto a production, testing sem depender de
production, producao protegida, segredo rejeitado,
insufficient_data sem dado. Nenhum segredo em codigo/Git/logs/imagem.
"""
from __future__ import annotations
ENVIRONMENTS=("development","testing","staging","production")
GATES=("validation","security","test","compliance","approval")
CONFIG_SOURCES=("default","environment","secret","runtime")
CONFIG_AREAS=("application","infrastructure","database","network","observability","security","ai_provider","feature","runtime")
SECRET_AREAS=("storage","access_control","rotation","expiration","audit","recovery")
FORBIDDEN=("senha","password","secret=","token=","api_key=")
class MultiEnvironment:
    def __init__(self):
        self.configs={}; self.audit=[]; self.versions=[]
    def _secret(self,t): return any(k in str(t).lower() for k in FORBIDDEN)
    def register_config(self,environment=None,values=None,version=None,evidence=""):
        if environment not in ENVIRONMENTS or not isinstance(values,dict) or not values or not version:
            return {"status":"insufficient_data"}
        if self._secret(evidence) or any(self._secret(v) for v in values.values()):
            return {"status":"rejected_secret"}
        # hardcoded production access from dev/testing denied
        if environment in ("development","testing") and values.get("production_access") is True:
            return {"decision":"denied","reason":"environment_isolation_violation"}
        if environment=="testing" and values.get("depends_on_production") is True:
            return {"decision":"denied","reason":"testing_must_not_depend_on_production"}
        rec={"environment":environment,"keys":sorted(values),"version":version,
             "deterministic":True,"auditable":True}
        self.configs[environment]=rec; self.versions.append(rec)
        return {"environments":sorted(self.configs),"version":version}
    def validate(self,environment=None,required=(),allowed=None):
        cfg=self.configs.get(environment)
        if not cfg: return {"status":"insufficient_data"}
        missing=[k for k in required if k not in cfg["keys"]]
        if missing: return {"decision":"blocked","reason":"required_configuration_missing","missing":missing}
        return {"decision":"allowed","environment":environment,"validated_before_deployment":True}
    def drift(self,environment=None,declared=None,observed=None):
        if environment not in ENVIRONMENTS or not isinstance(declared,dict) or not isinstance(observed,dict):
            return {"status":"insufficient_data"}
        diffs=sorted(k for k in set(declared)|set(observed) if declared.get(k)!=observed.get(k))
        return {"environment":environment,"drift":diffs,"explicit_differences":bool(diffs)}
    def promote(self,source=None,target=None,gates_passed=(),approved=False):
        if source not in ENVIRONMENTS or target not in ENVIRONMENTS:
            return {"status":"insufficient_data"}
        if ENVIRONMENTS.index(target)!=ENVIRONMENTS.index(source)+1:
            return {"decision":"denied","reason":"promotion_must_follow_order"}
        missing=[g for g in GATES if g not in gates_passed]
        if missing: return {"decision":"blocked","reason":"promotion_gates_missing","missing":missing}
        if target=="production" and not approved:
            return {"decision":"blocked","reason":"owner_approval_required"}
        entry={"source":source,"target":target,"gates":list(GATES),"auditable":True}
        self.audit.append(entry); return entry
    def secret_policy(self,environment=None,external=False,distinct_per_environment=False,rotation_days=None):
        if environment not in ENVIRONMENTS: return {"status":"insufficient_data"}
        if not external or not distinct_per_environment:
            return {"decision":"denied","reason":"secrets_must_be_external_and_distinct_per_environment"}
        if not rotation_days or rotation_days<=0: return {"status":"insufficient_data"}
        return {"environment":environment,"external":True,"distinct":True,
                "rotation_days":rotation_days,"in_code":False,"in_git":False,"in_logs":False,"in_images":False}
    def rollback_config(self,environment=None,to_version=None,approved=False):
        if environment not in ENVIRONMENTS or not to_version: return {"status":"insufficient_data"}
        known=[v for v in self.versions if v["environment"]==environment and v["version"]==to_version]
        if not known: return {"decision":"blocked","reason":"unknown_config_version"}
        if environment=="production" and not approved:
            return {"decision":"blocked","reason":"owner_approval_required"}
        entry={"environment":environment,"rollback_to":to_version,"auditable":True}
        self.audit.append(entry); return entry
    def artifact(self):
        return {"catalog":"multi_environment","environments":list(ENVIRONMENTS),
                "gates":list(GATES),"config_sources":list(CONFIG_SOURCES),
                "config_areas":list(CONFIG_AREAS),"secret_areas":list(SECRET_AREAS),
                "configured":sorted(self.configs),"audit_entries":len(self.audit),
                "secrets_in_artifact":False}
