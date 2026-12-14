# Runbook — Cost & Resource Governance (issue #129)

1. Declare a política de cada ambiente em uso (alocações, retenções,
   scaling, cleanup/shutdown/runaway, budget se houver valor real).
2. Registre cada recurso com owner e tags; recurso sem owner não entra.
3. Registre amostras de uso declaradas (CPU, memória, storage, rede,
   execuções, provider/API, backup, observability, registry) na unidade
   da alocação; custo só com fonte, moeda e período declarados.
4. Rode `python scripts/cost_resource_baseline_report.py`: exit 2 lista
   blockers/warnings — corrija a declaração ou o recurso, nunca invente
   número para fechar o gate.
5. Warning/critical/exhaustion: avise o owner do recurso; anomalia:
   compare com a amostra anterior declarada antes de agir.
6. Cleanup: use o relatório `cleanup` como plano; execução exige
   aprovação do owner e nunca inclui produção.
Troubleshooting: "insufficient data" = falta declaração; "stale" =
amostra mais velha que `LLM_COST_BASELINE_USAGE_STALE_HOURS`.

<!-- ci retrigger: deploy development transient failure, suite green -->
