# Networking — runbook (V1.32 #156)

Modelo local/provider-neutral. Nenhum comando aqui altera rede real.

## Arquitetura
Internet → DNS → (CDN/WAF) → Load Balancer → Ingress → segmento
`app` (UI, API, Agent Runtime, Workers) → segmento `private-data`
(database, memory, knowledge, storage, observability) → egress
controlado → AI Providers/APIs externas.

## Regras
- Privado por default; deny by default; acesso explícito.
- Componentes de dados nunca acessíveis pela Internet.
- Egress só para hosts da allowlist (`LLM_NET_EGRESS_ALLOWLIST`),
  sempre com TLS.
- Load balancer só envia tráfego a backends saudáveis.
- Logs de rede registram source/destination/port/protocol/action/
  timestamp/environment — nunca segredos ou payloads.

## Operação
- Dashboard: `GET /api/v1/networking/dashboard`
- Relatórios: `GET /api/v1/networking/reports/{health,connectivity,security,load-balancer,capacity,tls}`
- CLI: `python scripts/networking_report.py --report health`
- TLS: declarar expirações; alerta dentro de `LLM_NET_TLS_WARN_DAYS`.
- Capacidade: declarar `LLM_NET_CONNECTION_CAPACITY` e
  `LLM_NET_BANDWIDTH_MBPS_CAPACITY`; sem declaração, o sistema
  responde "insufficient data" em vez de inventar números.

## Troubleshooting
- Fluxo negado: conferir regras allow (source/destination/port) e a
  auditoria em `data/networking/networking-events.jsonl`.
- Egress negado: host fora da allowlist (deny by default).
- Sem backend saudável: verificar health checks declarados.
- Certificado "expiring/expired": renovar fora do sistema e
  atualizar a expiração declarada.
