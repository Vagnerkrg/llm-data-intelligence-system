# Service communication — runbook (issue #133)

Modelo local e declarado de comunicação entre serviços. Não abre
conexões, não resolve DNS real e não move tráfego.

## Declarar serviços e políticas
- `LLM_SVC_SERVICES`: JSON com serviços lógicos (nome, versão,
  visibilidade, tipo, protocolo, endpoints versionados, healthy).
- `LLM_SVC_POLICIES`: JSON com políticas de chamada (consumer,
  provider, timeout_ms obrigatório, max_retries só idempotente,
  total_budget_ms, backoff, circuit_breaker, external).

## Verificar
```bash
python scripts/service_comm_report.py
# exit 0 = registry ok; exit 2 = insufficient data ou violações
```

## API
- `GET /api/v1/service-comm/dashboard|report|discover/{name}` (read)
- `POST /api/v1/service-comm/assess|contract` (execute)

## Regras
- Banco, storage, cache, runtime e observabilidade nunca públicos.
- Serviço público exige HTTPS/TLS.
- Retry apenas em chamadas idempotentes, com teto e orçamento total.
- Provedor externo deve declarar circuit breaker.
- Versão interna: mesmo major = compatível; quebra de major exige
  nova versão de endpoint e janela de deprecação declarada.
