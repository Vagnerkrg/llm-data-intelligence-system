# ADR-019-039 — Cloud Cost & Resource Governance baseline (issue #129)

## Decisão
Baseline declarado em `src/cost_resource_baseline/`: políticas por
ambiente (alocação request/limit por tipo de recurso, retenção das seis
classes, scaling guardrails, cleanup/shutdown/runaway, budget declarado)
e inventário de recursos classificados por ambiente, criticidade e classe
de custo, sempre com owner e tags obrigatórias
(environment/service/owner conferidas contra os campos).

## Fronteiras (sem duplicar)
- #142: quotas e guardrail de provisionamento — aqui não há quota nem
  decisão allow/deny de provisionar.
- #162/#149: FinOps em moeda e ciclo de otimização — aqui custo só existe
  como valor declarado com fonte; nenhum preço é estimado.
- #160: autoscaling — aqui só o guardrail declarado min/max.

## Regras
Stdlib, provider-neutral, custo local 0.0. Uso e custo só de amostras
declaradas; sem política/recurso/amostra o veredito é
"insufficient data" (fail-closed). Utilização warning/critical e
exhaustion derivam de used/limit declarados; anomalia compara amostras
declaradas consecutivas. Cleanup é plano com aprovação do owner, nunca
executado, e produção é sempre protegida. Campos com aparência de
segredo são rejeitados e nunca gravados. Desenvolvimento local não
depende de recurso pago.
