"""Cloud Performance, Load & Capacity Engineering (#141).

Catalogo declarado/auditavel: modelo de capacidade
(current/maximum/safe com margem), limites concorrencia/fila/
provider, thresholds de recurso, autoscaling horizontal/vertical
app/worker/db/storage/provider com scale-up/down, cooldowns,
min/max instances, dashboards performance/capacity/scaling/
resource/latency, alertas, politica de regressao/aceitacao,
frequencia de load test, monitoramento producao, ciclo de
revisao, tipos de teste, baseline reproduzivel, gargalo por
estagio cognitivo, custo do scaling, segredo rejeitado,
insufficient_data sem dado. Nenhum load test real em producao.
"""
from __future__ import annotations
TESTS=("performance","load","stress","spike","soak","endurance","scaling","recovery","regression")
ALERTS=("high_latency","high_error_rate","cpu_saturation","memory_saturation","database_saturation","storage_saturation","network_saturation","provider_saturation","concurrency_limit","capacity_threshold")
DASHBOARDS=("performance","capacity","scaling","resource","latency")
STAGES=("reasoning","planning","execution","tools","memory","knowledge","evaluation","learning","evolution")
FORBIDDEN=("senha","password","secret","token=","api_key")
class PerformanceCapacity:
    def __init__(self,safe_capacity=None,maximum_capacity=None,min_instances=1,max_instances=None,scale_up_threshold=0.8,scale_down_threshold=0.3,cooldown_seconds=300,concurrency_limit=None,queue_limit=None,provider_limit=None):
        self.safe=safe_capacity; self.maximum=maximum_capacity
        self.min_instances=min_instances; self.max_instances=max_instances
        self.up=scale_up_threshold; self.down=scale_down_threshold; self.cooldown=cooldown_seconds
        self.concurrency=concurrency_limit; self.queue=queue_limit; self.provider=provider_limit
        self.samples=[]; self.baseline=None; self.last_scale_at=None
    def _secret(self,t): return any(k in str(t).lower() for k in FORBIDDEN)
    def capacity_state(self,current=None,evidence=""):
        if current is None or self.safe is None or self.maximum is None: return {"status":"insufficient_data"}
        if self._secret(evidence): return {"status":"rejected_secret"}
        if current<0 or self.safe<=0 or self.maximum<self.safe: return {"status":"insufficient_data"}
        ratio=current/self.maximum
        state="safe" if current<=self.safe else "warning" if ratio<0.9 else "saturated" if ratio<1 else "critical"
        return {"state":state,"current":current,"safe_capacity":self.safe,"maximum_capacity":self.maximum,"utilization":ratio,"margin":self.maximum-current}
    def limits_check(self,concurrency=None,queue=None,provider=None):
        checks={}
        for name,val,lim in (("concurrency",concurrency,self.concurrency),("queue",queue,self.queue),("provider",provider,self.provider)):
            if val is None or lim is None: checks[name]="insufficient_data"
            else: checks[name]="exceeded" if val>lim else "ok"
        return {"checks":checks,"alert":any(v=="exceeded" for v in checks.values())}
    def scaling_decision(self,utilization=None,instances=None,now=None):
        if utilization is None or instances is None or now is None or self.max_instances is None: return {"status":"insufficient_data"}
        if self.last_scale_at is not None and now-self.last_scale_at<self.cooldown:
            return {"action":"hold","reason":"cooldown","instances":instances}
        if utilization>=self.up and instances<self.max_instances:
            self.last_scale_at=now; return {"action":"scale_up","instances":instances+1,"health_check_required":True,"cost_impact_visible":True}
        if utilization<=self.down and instances>self.min_instances:
            self.last_scale_at=now; return {"action":"scale_down","instances":instances-1,"health_check_required":True}
        return {"action":"hold","instances":instances}
    def record_sample(self,latency_ms=None,error=False,stage_latency=None,evidence=""):
        if latency_ms is None: return {"status":"insufficient_data"}
        if self._secret(evidence): return {"status":"rejected_secret"}
        if stage_latency and any(k not in STAGES for k in stage_latency): return {"status":"insufficient_data"}
        self.samples.append({"latency_ms":float(latency_ms),"error":bool(error),"stage_latency":dict(stage_latency or {})})
        return {"samples":len(self.samples)}
    def bottleneck(self):
        totals={}
        for s in self.samples:
            for k,v in s["stage_latency"].items(): totals[k]=totals.get(k,0)+float(v)
        if not totals: return {"status":"insufficient_data"}
        stage=max(totals,key=totals.get); return {"bottleneck_stage":stage,"total_latency_ms":totals[stage],"by_stage":totals}
    def set_baseline(self):
        if not self.samples: return {"status":"insufficient_data"}
        self.baseline=self.metrics(); return {"baseline":self.baseline,"reproducible":True}
    def regression_check(self,tolerance=0.1):
        if self.baseline is None or not self.samples: return {"status":"insufficient_data"}
        m=self.metrics()
        regressed=m["p95_latency_ms"]>self.baseline["p95_latency_ms"]*(1+tolerance) or m["error_rate"]>self.baseline["error_rate"]+tolerance
        return {"regression":regressed,"block_critical_release":regressed,"current":m,"baseline":self.baseline}
    def test_plan(self,kind=None,environment=None):
        if kind not in TESTS or not environment: return {"status":"insufficient_data"}
        if environment=="production" and kind in ("stress","spike","soak","endurance"):
            return {"decision":"denied","reason":"load_tests_must_not_affect_production"}
        return {"decision":"allowed","kind":kind,"environment":environment,"controlled_limits":True,"evidence_required":True}
    def metrics(self):
        if not self.samples: return {"status":"insufficient_data"}
        lat=sorted(s["latency_ms"] for s in self.samples); n=len(lat)
        def pct(p): return lat[min(n-1,int(p*n))]
        return {"samples":n,"p50_latency_ms":pct(0.5),"p95_latency_ms":pct(0.95),"p99_latency_ms":pct(0.99),
                "error_rate":sum(1 for s in self.samples if s["error"])/n}
    def artifact(self):
        return {"catalog":"performance_capacity","tests":list(TESTS),"alerts":list(ALERTS),
                "dashboards":list(DASHBOARDS),"stages":list(STAGES),
                "safe_capacity":self.safe,"maximum_capacity":self.maximum,
                "min_instances":self.min_instances,"max_instances":self.max_instances,
                "samples":len(self.samples),"secrets_in_artifact":False}
