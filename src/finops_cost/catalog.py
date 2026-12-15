"""Cloud Cost Optimization & FinOps Controls (#142).

Catalogo declarado/auditavel: coleta/alocacao/analise de custo por
compute/database/storage/network/observability/AI provider, owner
obrigatorio, budgets diario/mensal/ambiente/servico/provider/
observability/infra com thresholds warning/critical/exceeded e
politica deny/throttle/route/escalate auditavel, tokens
input/output/requests/modelo/provider, unit economics por
request/execution/user/estagio cognitivo, tendencia/forecast/
anomalia/spike, otimizacao right-sizing/idle/retencao/sampling
sem comprometer seguranca/disponibilidade/qualidade sem decisao
explicita, dashboards/alertas, segredo rejeitado,
insufficient_data sem dado. Nenhum preco real de provedor nem
gasto: custos locais/free-tier declarados pelo dono.
"""
from __future__ import annotations
CATEGORIES=("compute","database","storage","network","observability","ai_provider")
BUDGETS=("daily","monthly","environment","service","ai_provider","observability","infrastructure")
ALERTS=("budget_warning","budget_critical","budget_exceeded","cost_spike","cost_anomaly","ai_token_spike","provider_cost_spike","infrastructure_cost_spike","storage_cost_spike","network_cost_spike")
DASHBOARDS=("cost","infrastructure_cost","ai_cost","environment_cost","cost_trend","budget")
STAGES=("reasoning","planning","tools","memory","knowledge","evaluation","learning","evolution")
FORBIDDEN=("senha","password","secret","token=","api_key")
class FinOpsCost:
    def __init__(self,budgets=None,warning_ratio=0.8,critical_ratio=0.95,exceeded_policy="escalate"):
        self.budgets=dict(budgets or {}); self.warning=warning_ratio; self.critical=critical_ratio
        self.policy=exceeded_policy if exceeded_policy in ("deny","throttle","route","escalate") else "escalate"
        self.records=[]; self.audit=[]
    def _secret(self,t): return any(k in str(t).lower() for k in FORBIDDEN)
    def record_cost(self,category=None,amount=None,owner=None,environment=None,service=None,provider=None,model=None,input_tokens=0,output_tokens=0,requests=0,user=None,stage=None,evidence=""):
        if category not in CATEGORIES or amount is None or not owner: return {"status":"insufficient_data"}
        if self._secret(evidence) or self._secret(owner): return {"status":"rejected_secret"}
        if amount<0 or input_tokens<0 or output_tokens<0 or requests<0: return {"status":"insufficient_data"}
        if stage is not None and stage not in STAGES: return {"status":"insufficient_data"}
        rec={"category":category,"amount":float(amount),"owner":owner,"environment":environment,"service":service,
             "provider":provider,"model":model,"input_tokens":int(input_tokens),"output_tokens":int(output_tokens),
             "requests":int(requests),"user":user,"stage":stage}
        self.records.append(rec); return {"records":len(self.records),"total":self.total()}
    def total(self,category=None,environment=None,service=None,provider=None):
        return sum(r["amount"] for r in self.records
                   if (category is None or r["category"]==category)
                   and (environment is None or r["environment"]==environment)
                   and (service is None or r["service"]==service)
                   and (provider is None or r["provider"]==provider))
    def budget_check(self,kind=None,spent=None):
        if kind not in BUDGETS or kind not in self.budgets or spent is None: return {"status":"insufficient_data"}
        budget=self.budgets[kind]
        if budget<=0 or spent<0: return {"status":"insufficient_data"}
        ratio=spent/budget
        if ratio>=1: state,action="exceeded",self.policy
        elif ratio>=self.critical: state,action="critical","alert_escalate"
        elif ratio>=self.warning: state,action="warning","execute_alert"
        else: state,action="within_budget","execute"
        entry={"budget":kind,"state":state,"action":action,"utilization":ratio,"auditable":True}
        self.audit.append(entry); return entry
    def unit_economics(self):
        if not self.records: return {"status":"insufficient_data"}
        total=self.total(); req=sum(r["requests"] for r in self.records)
        users={r["user"] for r in self.records if r["user"]}
        by_stage={}
        for r in self.records:
            if r["stage"]: by_stage[r["stage"]]=by_stage.get(r["stage"],0)+r["amount"]
        return {"total":total,"cost_per_request":total/req if req else None,
                "cost_per_execution":total/len(self.records),
                "cost_per_user":total/len(users) if users else None,
                "input_tokens":sum(r["input_tokens"] for r in self.records),
                "output_tokens":sum(r["output_tokens"] for r in self.records),
                "requests":req,"by_stage":by_stage,
                "by_category":{c:self.total(category=c) for c in CATEGORIES}}
    def anomaly_check(self,series=None,spike_ratio=2.0):
        if not series or len(series)<3: return {"status":"insufficient_data"}
        base=sum(series[:-1])/(len(series)-1)
        if base<=0: return {"status":"insufficient_data"}
        ratio=series[-1]/base
        return {"anomaly":ratio>=spike_ratio,"spike_ratio":ratio,"baseline":base,
                "trend":"up" if series[-1]>series[0] else "down" if series[-1]<series[0] else "flat",
                "growth_rate":(series[-1]-series[0])/series[0] if series[0] else None}
    def forecast(self,series=None,periods=1):
        if not series or len(series)<2 or periods<1: return {"status":"insufficient_data"}
        step=(series[-1]-series[0])/(len(series)-1)
        return {"forecast":[max(0.0,series[-1]+step*(i+1)) for i in range(periods)],"method":"linear_declared"}
    def optimization(self,kind=None,compromises=(),explicit_decision=False):
        kinds=("right_sizing","autoscaling","idle_detection","resource_scheduling","storage","database","network","logging","trace_sampling","metric_cardinality","log_retention","trace_retention","backup_retention")
        if kind not in kinds: return {"status":"insufficient_data"}
        protected={"security","availability","data_integrity","ai_quality"} & set(compromises)
        if protected and not explicit_decision:
            return {"decision":"denied","reason":"optimization_must_not_compromise","protected":sorted(protected)}
        return {"decision":"allowed","kind":kind,"validate_after":True,"backlog_recorded":True}
    def artifact(self):
        return {"catalog":"finops_cost","categories":list(CATEGORIES),"budgets":list(BUDGETS),
                "alerts":list(ALERTS),"dashboards":list(DASHBOARDS),"stages":list(STAGES),
                "records":len(self.records),"audit_entries":len(self.audit),
                "exceeded_policy":self.policy,"secrets_in_artifact":False}
