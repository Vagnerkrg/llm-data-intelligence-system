# FinOps — arquitetura e operação (V1.32 #162)

Fluxo: recursos → coleta (registros declarados) → alocação →
análise → budget/forecast → otimização → validação → dashboard.

## Modelo de custo

Compute (API/workers), Data (DB/storage), Network (egress),
AI provider (tokens por execução) e Monitoring compõem o total.
AI cost flow: request → execution → model call → tokens →
provider cost → execution cost → atribuição → dashboard.

## Relatórios

`daily_cost`, `monthly_cost`, `cost_by_service`,
`cost_by_environment`, `ai_cost`, `optimization`,
`cost_anomaly`, `budget`, `unit_economics`, `cleanup` — via API
`/api/v1/finops/reports/{name}` ou `scripts/finops_report.py`.

## Budgets e forecasting

Budget mensal por ambiente via `LLM_FINOPS_BUDGET_<AMBIENTE>`
(0 = não declarado → "insufficient data"). Alerta em
`LLM_FINOPS_BUDGET_ALERT_FRACTION` (padrão 0.8); forecast linear
a partir dos dias declarados do mês.

## Scheduling e cleanup

Development/testing/staging podem ter cleanup agendado após
aprovação; produção é protegida e só admite revisão manual.
Expiração entra no plano como motivo; operações destrutivas
nunca são executadas por esta camada.

## Governança

`LLM_FINOPS_BUDGET_OWNER`, `LLM_FINOPS_RESOURCE_OWNER`,
`LLM_FINOPS_APPROVAL_THRESHOLD` (0 = toda estimativa precisa de
aprovação), tetos `LLM_FINOPS_MAX_INSTANCES/WORKERS/STORAGE_GB/
TOKENS_PER_DAY`. Revisões: semanal operacional (idle, anomalias,
top drivers) e mensal de custo (budget vs real, forecast, unit
economics). Auditoria em `data/finops/audit.jsonl`.

## Troubleshooting

- Dashboard "insufficient data": nenhum `amount` declarado ainda.
- Budget sem status: budget do ambiente não declarado (0.0).
- Anomalia vazia: menos de 3 dias declarados ou mediana zero.
