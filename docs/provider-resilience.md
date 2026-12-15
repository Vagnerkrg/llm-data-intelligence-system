# Cloud AI/LLM Provider Resilience & Governance (#140)

Catalogo declarado e auditavel (nenhuma chamada real): router
primary/secondary/fallback desacoplado do dominio cognitivo;
health, timeout explicito, retry com limite e backoff
exponencial, circuit breaker closed/open/half-open com cooldown
e health test, rate limit respeitado, failover controlado sem
mascarar incidente, recovery monitoring; classificacao de erro;
correlation_id/execution_id/provider request id; metricas de
latencia, erro, disponibilidade, tokens, custo e uso; governanca
de modelo (allowlist, versao, deprecacao, upgrade aprovado,
rollback, deteccao de mudanca, compatibilidade); governanca de
custo (budget tokens/requests/provider/dia/mes, thresholds,
alertas, anomalia); seguranca (credencial externalizada, rotacao,
acesso, residencia, dado sensivel nunca enviado sem autorizacao);
governanca de provider (permitidos, operacoes, permissoes, risco,
aprovacao humana quando aplicavel); dashboards health/cost/usage/
error e alertas availability/latency/error/rate-limit/cost/token/
model-failure/degradation declarados; segredo rejeitado; sem dado,
`insufficient_data` (nunca inventar).

## Gaps honestos
- Integracao real com providers, dashboards/alertas reais,
  simulacao de falha/failover em ambiente real, compatibilidade
  ponta a ponta com #135-#139 e validacao de resiliencia real
  seguem abertos. Sem gasto/conta nova.
