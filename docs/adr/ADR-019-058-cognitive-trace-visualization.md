# ADR-019-058 — Cognitive Trace Visualization vanilla sobre o contrato de observabilidade

## Status

Proposto em staging da issue #107; integração e merge pendentes de
autorização.

## Contexto

O Execution Dashboard (#106) navega para `#/trace/<execution_id>`,
mas a rota ainda mostrava placeholder. A visualização do trace
precisa demonstrar o ciclo Reasoning → Planning → Execution →
Evaluation → Learning → Evolution a partir dos eventos do
Observability/API Contract, sem reproduzir lógica interna do
backend, sem reconstruir eventos e sem expor dados sensíveis. O
produto precisa funcionar como SaaS e on-premise, inclusive
offline para os arquivos estáticos, sem segredos no frontend.

## Decisão

- Implementar `frontend/trace.js` vanilla, sem build nem
  dependências, como camada de estado testável sob Node.
- Consumir somente `getExecutionTrace()` do API Client (#103)
  (`GET /executions/{id}/trace`); nenhum `fetch` direto na view.
- Preservar a ordem exata dos eventos retornada pelo backend;
  agrupamento por estágio/categoria é apenas apresentação e mantém
  a ordem dentro de cada grupo. Nenhuma causalidade, timestamp ou
  duração é inferida: duração só aparece quando declarada
  (`duration_ms` na metadata ou duração total do trace).
- Estado do evento vem do status declarado ou de sufixo de ciclo
  de vida explícito no tipo declarado; o restante é
  honestamente "estado desconhecido".
- Categorias tool/memory/knowledge/governance/security são lidas
  do estágio/tipo/componente declarados; eventos não reconhecidos
  ficam em "outros eventos".
- Metadata sanitizada na camada (chaves/valores com aparência de
  segredo descartados); mensagem de erro do backend nunca é
  copiada para o modelo da UI.
- Atualização incremental por polling sequencial e limitado
  enquanto o status declarado for não terminal, preservando
  seleção/expansão quando o evento continua existindo; parada em
  terminal/401/403/404/saída da rota/orçamento.
- Traces grandes têm janela de renderização configurável
  (`traceMaxEvents`) com truncamento declarado na tela.
- Renderização no shell com `textContent`, CSS sobre tokens #101,
  layout responsivo e estados textuais acessíveis (marca + palavra,
  nunca só cor).
- Gate declarado `src/ui_trace/` com evidência fresca e aprovação
  independente; vazio retorna `insufficient data`.

## Consequências

- A view não afirma eventos, estágios ou durações que o backend
  não declarou; estágio sem eventos aparece como aguardando, sem
  eventos inventados.
- Erros e métricas declarados são exibidos em painéis próprios,
  sem virar eventos reconstruídos.
- A integração precisa validar o contrato real de trace
  (V1.28/V1.29), segurança V1.30, compatibilidade #103/#106,
  acessibilidade e responsivo antes de declarar o gate pronto.
- Custo local 0.0; nenhum serviço pago ou provedor é exigido.
