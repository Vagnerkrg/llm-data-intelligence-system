# End-to-end cognitive user flow (#117)

Consolida #101–#116 num fluxo único, sem duplicar lógica cognitiva:
Query (#105) → `POST /ask` via API Client (#103) → `execution_id` →
Cognitive Dashboard (#116) → Execution (#106) / Trace (#107) /
Memory+Knowledge (#108) / Learning+Evolution (#109) / History
(#110) / System Status (#114), com auth (#104), estados (#111),
observabilidade (#114) e telemetria (#115).

## Camada de fluxo

`frontend/e2e-flow.js` (vanilla, offline SaaS/on-premise) só
preserva contexto e decide navegação/recuperação — nunca faz fetch,
nunca usa web storage, nunca recebe segredo:

- grafo de navegação a partir do Cognitive Dashboard e `routeFor`
  preservando `execution_id` em todas as views de execução;
- refresh/direct route/back-forward: o hash sozinho recupera view +
  execução (`parseRoute`/`recoverFromHash`); trilha em memória;
- contexto propagado a trace/memory/knowledge/learning/evolution =
  ids opacos (`executionId`/`correlationId`) apenas; resumo da
  query truncado em memória, descartado se parecer segredo/e-mail;
- lifecycle completed/running/failed/timeout/unavailable/unknown
  (desconhecido nunca vira saudável) e polling só em running com
  orçamento — término em estado terminal ou esgotamento;
- interrupção de autenticação guarda rota de retorno para retomar
  após login; autorização (403) não retoma e mantém a sessão
  (401 ≠ 403);
- recuperação de falha de API com retry limitado (nunca em
  401/403/404/validação) e mensagens fixas seguras;
- resposta final propagada sanitizada (valor com aparência de
  segredo/e-mail é descartado, nunca renderizado).

O shell (`app.js` da #116) fia minimamente: cria o controlador com
`flowMaxRetryAttempts`/`flowQueryContextMaxLength` da config
pública, registra entrada de rota e interrupções de guard.

## Gate

`src/ui_e2e_flow/` (66 tópicos), API `/api/v1/ui-e2e-flow/*`
read/execute, CLI `scripts/ui_e2e_flow_report.py` (exit 0 só
ready). Vazio = "insufficient data"; ready exige declaração fresca,
aprovador independente, validação #103–#111/#114/#115/#116 e
compatibilidade V1.27–V1.30. Ready não prova o fluxo contra o
backend real — isso é validado na integração.
