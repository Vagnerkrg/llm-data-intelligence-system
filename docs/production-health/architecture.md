# Production Health & Operational Readiness (#127)

Modelo declarado, stdlib, provider-neutral, custo 0.0.

## Componentes e estados
`api`, `ui`, `agent_runtime`, `cognitive_pipeline`, `database`, `storage`,
`external_providers`, `observability` — cada um `healthy`, `degraded`,
`unavailable` ou `unknown`, a partir da observação declarada mais recente
de cada tipo de check (`liveness`, `readiness`, `startup`, `dependency`)
dentro da janela de frescor (`LLM_PROD_HEALTH_FRESHNESS_SECONDS`, 300s).
Sem readiness fresca o componente é `unknown`; cobertura abaixo de
`LLM_PROD_HEALTH_MIN_COVERAGE` (0.8) = "insufficient data".

## Gate de prontidão
`readiness` só é `ready` com todos os componentes `healthy` — degraded,
unavailable ou unknown bloqueiam (fail-closed), com blockers nomeados.
Fluxo de deployment: startup → readiness → smoke → health verification →
monitoring → operational ready (verificações registradas com evidência).

## Métricas e thresholds
Amostras declaradas (requests, errors, latency p95, throughput, execuções,
timeouts, CPU/memória/storage, falhas de dependência, uptime) agregadas
sem inventar valores; error/success rate só com requests declarados.
Thresholds warning/critical por métrica geram findings (nenhuma
notificação enviada); threshold critical sem `runbook_link` é finding.

## API e CLI
`/api/v1/production-health/{dashboard,health,readiness,metrics,alerts}`
(read) e `POST checks|observations|metrics|thresholds|verifications|classify`
(execute). CLI `scripts/production_health_report.py`: exit 0 só se ready.
