# Cloud SLOs, SLIs & Reliability Engineering (#147)

Catalogo declarado e auditavel, local/gratis: telemetry (metrics/
logs/traces/events) -> SLIs -> SLOs com targets explicitos ->
error budget (100% - SLO) -> burn rate (fast/slow) -> reliability
decision. SLIs: availability, latency (P50/P95/P99), error rate,
success rate, execution/provider/recovery reliability. Politicas:
healthy = velocidade normal, warning = aumentar monitoramento,
critical = reduzir mudancas arriscadas, exhausted = foco em
reliability/change freeze/recuperacao. Gates de release/deployment
e condicoes de change freeze/recovery priority derivados do budget.
Integracao declarada com CI/CD, release, deployment, incident
response, performance, capacity, disaster recovery, security &
governance, AI provider governance e cost governance. Dashboard:
current SLO/SLI, target, error budget, burn rate, incidents,
availability, latency, error rate, execution/provider/recovery
reliability. SLO reporting, monthly reliability review e trend
analysis com acoes quando fora de healthy. Excecoes temporarias
exigem aprovador, expiracao e auditoria. Testes declarados:
availability, latency, reliability, failure injection, recovery,
failover, provider failure, deployment reliability, regression.
Segredo rejeitado; sem dado, `insufficient_data`; SLO sem dados
nao e inventado.

## Gaps honestos
- Telemetria/SLI reais, SLOs medidos em producao, alertas de burn
  reais, dashboard ao vivo e compatibilidade ponta a ponta
  (#138-#146, V1.30-V1.32) seguem abertos.
