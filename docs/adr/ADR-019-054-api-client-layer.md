# ADR-019-054 — API Client Layer da UI

- Status: proposto (staging da issue #103, aguardando integração)
- Contexto: arquitetura #101 e Application Shell #102; contrato
  público V1.29; segurança V1.30; produtos SaaS e on-premise.

## Decisão

1. Um único cliente vanilla (`frontend/api-client.js`) concentra HTTP,
   autenticação injetada, autorização refletida, timeout, retry,
   cancelamento, correlation/execution id, parsing, normalização e
   mapeamento de erros. Componentes nunca chamam `fetch` direto.
2. Transporte HTTP é abstração injetável; o padrão usa `fetch` com
   `credentials: "same-origin"`, sem dependências nem build.
3. Nenhuma credencial é armazenada no frontend. O provedor de
   autenticação pode injetar apenas `Authorization`/`X-API-Key` por
   requisição; valores não aparecem em modelos, erros, hooks ou logs.
4. Retry automático somente em GET idempotente. Criação de execução
   (`ask`) nunca é repetida automaticamente.
5. Modelos são tipados em `frontend/api-client.d.ts` e validados em
   runtime contra o contrato; resposta incompatível é erro de contrato.
6. `getExecutions()` não inventa endpoint: a V1.29 não tem listagem,
   então o método rejeita como não suportado até o contrato existir.
   `getSystemStatus()` usa o `GET /health` público já existente.

## Consequências

- Mudanças de contrato ficam concentradas no cliente e nos testes de
  contrato, sem alterações espalhadas pela UI.
- Histórico de execuções continua bloqueado por lacuna real do
  backend; a página de histórico deve mostrar esse estado honestamente
  até a listagem ser publicada.
- Autenticação completa da UI (login/sessão/escopos) continua em issue
  própria; esta camada apenas integra o provedor e trata 401/403.
- Gate declarado em `src/ui_api_client/` registra evidência da
  entrega; ready não prova segurança de uma implantação.
