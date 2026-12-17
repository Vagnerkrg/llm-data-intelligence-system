# ADR-019-056 — Query Interface

- Status: proposto (staging da issue #105, aguardando integração)
- Contexto: arquitetura #101, Application Shell #102, API Client
  #103, Authentication & Authorization #104; contrato público
  V1.29; segurança V1.30; SaaS e on-premise.

## Decisão

1. Uma camada de estado vanilla (`frontend/query.js`) concentra
   validação, estados da consulta, mapeamento sanitizado de erros,
   pipeline textual, exemplos e histórico recente. A Query Page no
   shell só renderiza e liga eventos.
2. Envio exclusivamente pelo API Client (#103) `ask()` →
   `POST /ask`. A UI não implementa reasoning/planning, não executa
   tools e não acessa Memory/Knowledge. Autorização é refletida do
   escopo `execute` declarado (#104); o backend recheca.
3. `execution_id` retornado é persistido no estado da UI e a
   navegação vai para `#/execution/<execution_id>` (Execution View
   preparada; dashboard completo em issue própria).
4. Erros têm mensagens fixas por status/kind (400/422, 401, 403,
   500, 502/503, timeout, cancelamento, rede, contrato). Detalhe
   interno nunca é exibido; só correlation/execution id seguros.
5. Limite de tamanho é guardrail de UX configurável
   (`queryMaxLength`, padrão 4000); o backend permanece
   autoritativo. Histórico recente só em memória, sem web storage.
6. Cancelamento aborta a requisição em andamento
   (`AbortController`); não afirma cancelamento da execução no
   backend, que não publica esse contrato.
7. Gate declarado em `src/ui_query/` registra evidência da
   entrega; ready não prova funcionamento contra backend real.

## Consequências

- Recarregar a página perde recentes e o `execution_id` em estado
  (a URL `#/execution/<id>` preserva o identificador).
- Se o backend publicar limite de consulta ou cancelamento de
  execução, a UI passa a refletir o contrato sem mudar o shell.
