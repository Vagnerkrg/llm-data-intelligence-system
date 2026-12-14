from dataclasses import dataclass, field, asdict

COMPONENTS=("ui","api","agent_runtime","persistence","storage","observability","container_registry","ci_cd")
ENVIRONMENTS=("development","testing","staging","production")
STRICT_ENVIRONMENTS=("staging","production")
STRATEGIES=("container","image","registry","configuration","secrets","networking","persistence","storage","model_artifact","resource","health_check","readiness","liveness","ci_cd","deployment","rollback","observability","security","api_deployment_model","ui_deployment_model","data_migration","backup","disaster_recovery","scaling","provider_abstraction","app_infra_boundaries","configuration_ownership","operational_ownership")
DECISION_STATUSES=("proposed","accepted","superseded","rejected")
PAID_PROVIDERS=("aws","azure","gcp","google cloud","amazon web services","microsoft azure")
SECRET_MARKERS=("password","secret_value","api_key","token_value","private_key")

def reject_secrets(payload):
    for k,v in (payload or {}).items():
        if any(m in str(k).lower() for m in SECRET_MARKERS) and v:
            raise ValueError(f"secret-like field rejected: {k}")

@dataclass
class ArchitectureDecision:
    decision_id: str
    title: str
    strategy: str
    status: str
    declared_by: str
    context: str = ""
    decision: str = ""
    alternatives: list = field(default_factory=list)
    tradeoffs: list = field(default_factory=list)
    consequences: list = field(default_factory=list)
    components: list = field(default_factory=list)
    environments: list = field(default_factory=list)
    provider_specific: bool = False
    abstraction_note: str = ""
    supersedes: str = ""
    def validate(self):
        if not self.decision_id or not self.title or not self.declared_by:
            raise ValueError("decision_id, title and declared_by are required")
        if self.strategy not in STRATEGIES: raise ValueError(f"unknown strategy: {self.strategy}")
        if self.status not in DECISION_STATUSES: raise ValueError(f"unknown status: {self.status}")
        for c in self.components:
            if c not in COMPONENTS: raise ValueError(f"unknown component: {c}")
        for e in self.environments:
            if e not in ENVIRONMENTS: raise ValueError(f"unknown environment: {e}")
        if self.status=="accepted":
            if not self.decision: raise ValueError("accepted decision requires decision text")
            if not self.tradeoffs: raise ValueError("accepted decision requires declared trade-offs")
        if self.provider_specific and not self.abstraction_note:
            raise ValueError("provider-specific decision requires abstraction_note (provider-neutral rule)")
        text=(self.title+" "+self.decision).lower()
        if any(p in text for p in PAID_PROVIDERS) and not self.provider_specific:
            raise ValueError("paid provider named without provider_specific declaration")
        return self
    def to_dict(self): return asdict(self)
    @classmethod
    def from_dict(cls,d): reject_secrets(d); return cls(**{k:v for k,v in d.items() if k in cls.__dataclass_fields__}).validate()
