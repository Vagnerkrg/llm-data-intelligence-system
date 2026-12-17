# ADR-019-065 — UI Observability & System Status Dashboard (#114)

## Contexto
A rota `#/system-status` era um placeholder do shell (#102). A issue
pede dashboard de saúde operacional consumindo exclusivamente
contratos públicos, sem lógica de observabilidade no frontend. O
fluxo da issue cita `GET /system/status`, mas o contrato publicado
(#103) oferece `getSystemStatus()` sobre o `GET /health` existente
(`status/app/version/environment`).

## Decisão
- Camada vanilla `frontend/system-status.js` consumindo somente
  `apiClient.getSystemStatus()`; nenhuma rota inventada, nenhum
  health check direto, nenhuma inferência de saúde.
- Mapeamento de status fail-honest: desconhecido nunca vira
  saudável; indisponível nunca vira vazio; manutenção quando
  declarada.
- Componentes/métricas/incidentes/observabilidade só quando
  declarados pelo backend e com escopo `read` (permission-aware);
  401/403 limpam detalhes. Sanitização de metadata e mascaramento
  de segredo/e-mail/IP/host interno.
- Refresh manual + automático limitado (intervalo mínimo de 10s,
  teto de tentativas, para ao sair da rota).
- Gate declarado `src/ui_system_status/` (tópicos da issue,
  aprovação independente, frescor, validação contra contrato e
  #103/#104/#106/#107/#109/#111, compatibilidade V1.28–V1.30).
  Vazio = "insufficient data".

## Consequências
Quando o backend publicar componentes/métricas (ou um endpoint de
status expandido no contrato), a view passa a exibi-los sem mudança
de arquitetura — basta o API Client normalizar os campos declarados.
Até lá, o dashboard mostra honestamente só o que o `/health` declara.
