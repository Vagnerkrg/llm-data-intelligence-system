# ADR-019-057 — Execution Dashboard vanilla sobre contratos públicos

## Status

Proposto em staging da issue #106; integração e merge pendentes de
autorização.

## Contexto

A Query Interface (#105) captura `execution_id` e navega para a
Execution View, mas o shell ainda mostrava apenas placeholder e um
pipeline genérico. O dashboard precisa representar estado,
progresso e resultado sem duplicar lógica cognitiva nem inferir
dados que a API não retornou. O produto precisa funcionar como
SaaS e on-premise, inclusive offline para os arquivos estáticos,
sem segredos no frontend.

## Decisão

- Implementar `frontend/execution.js` vanilla, sem build nem
  dependências, como camada de estado testável sob Node.
- Consumir somente `getExecution` e `getCognitiveState` do API
  Client (#103); nenhum `fetch` direto no dashboard.
- Refletir autorização `read` do #104 antes da leitura, mantendo o
  backend como autoridade.
- Derivar ciclo de vida do status declarado e progresso somente de
  estágios cognitivos explicitamente concluídos.
- Polling sequencial e limitado para status não terminais, com
  parada em terminal/erro de acesso/404/saída da rota/orçamento.
- Estado parcial quando a execução existe mas o estado cognitivo
  ou uma atualização transitória falha.
- Cancelamento apenas por capacidade explícita
  `cancelExecution()` do cliente injetado; nenhum endpoint novo é
  presumido.
- Renderização no shell com `textContent`, CSS sobre tokens #101,
  layout responsivo e estados textuais acessíveis.
- Gate declarado `src/ui_execution/` com evidência fresca e
  aprovação independente; vazio retorna `insufficient data`.

## Consequências

- O dashboard não afirma progresso, duração, resposta ou
  cancelamento que o backend não declarou.
- Trace/memória/conhecimento/aprendizado/evolução ganham destinos
  de navegação, mas seus conteúdos continuam nas issues próprias.
- A integração precisa validar o contrato real V1.29, segurança
  V1.30, compatibilidade #103/#104/#105, acessibilidade e
  responsivo antes de declarar o gate como pronto.
- Custo local 0.0; nenhum serviço pago ou provedor é exigido.
