# Cost & Resource Governance — arquitetura (issue #129)

Environment → Resource Allocation (compute, memory, storage, network,
external providers, observability, registry, backup, artifact, log) →
Usage Monitoring (amostras declaradas) → Cost Attribution (só custo
declarado com fonte/moeda/período) → Thresholds (normal/warning/
critical/exhaustion) → Governance Action (plano, nunca execução).

- Política por ambiente: owner, alocações request/limit, retenção de
  storage/log/observability/artifact/container_image/backup, scaling
  min/max (produção min ≥ 1), cleanup, shutdown (development), runaway
  protection e budget declarado opcional.
- Recurso: ambiente, serviço, owner, tipo, criticidade, classe de custo,
  alocação, tags obrigatórias conferidas, classe de retenção e réplicas.
- Gate fail-closed: retenção não declarada, limite acima da alocação do
  ambiente, réplicas acima do guardrail, amostra ausente/velha ou
  exhaustion bloqueiam; warning/anomalia apenas avisam.
- API `/api/v1/cost-resource-baseline/*` (read nos GET, execute nos
  POST) e CLI `scripts/cost_resource_baseline_report.py` (exit 0 só se
  ready, 2 caso contrário).
