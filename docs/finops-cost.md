# Cloud Cost Optimization & FinOps Controls (#142)

Catalogo declarado e auditavel (sem preco real de provedor, sem
gasto/conta nova; custos locais/free-tier declarados pelo dono):
ciclo measure/understand/allocate/budget/monitor/optimize/
validate/repeat; coleta e alocacao por compute/database/storage/
network/observability/AI provider com owner obrigatorio;
budgets diario/mensal/ambiente/servico/AI provider/observability/
infraestrutura com thresholds warning/critical/exceeded e politica
deny/throttle/route/escalate auditavel; tokens input/output,
requests, modelo e provider observaveis; unit economics cost per
request/execution/user/provider/model/estagio cognitivo, infra/
observability/storage/network cost, growth rate e budget
utilization; tendencia, forecast declarado, anomalia e spike;
otimizacao right-sizing/autoscaling/idle/scheduling/storage/
database/network/logging/trace sampling/metric cardinality e
retencao log/trace/backup — nunca comprometendo seguranca,
disponibilidade, integridade ou qualidade de IA sem decisao
explicita; trade-offs custo x performance/disponibilidade/
observability/qualidade; dashboards cost/infra/AI/ambiente/
tendencia/budget e alertas budget/spike/anomalia/token/provider/
infra/storage/network declarados; ciclo de revisao, backlog de
otimizacao, KPI e cost SLO quando aplicavel; segredo rejeitado;
sem dado, `insufficient_data`.

## Gaps honestos
- Coleta real de billing/provider, dashboards/alertas reais,
  enforcement em ambiente real, baseline FinOps medido e
  compatibilidade ponta a ponta seguem abertos.
