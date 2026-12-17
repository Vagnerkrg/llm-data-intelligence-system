# Cognitive Dashboard (#116)

Visão consolidada de uma execução em `#/cognitive/<execution_id>`,
sobre o shell (#102), o API Client (#103) e a autenticação/
autorização (#104). Vanilla, sem build/dependências: funciona
offline on-premise e como frontend estático SaaS.

## O que mostra

- Resumo da execução: status (marca + palavra), timestamps,
  duração declarada, `correlation_id`, código de erro e ciclo de
  vida derivado apenas do status declarado.
- Pipeline cognitivo nos 9 estágios do contrato (reasoning,
  planning, execution, memory, knowledge, evaluation, learning,
  evolution, adaptation), com etapa ativa/concluída/falha/pendente
  e progresso somente por estágios explicitamente concluídos.
- Estado cognitivo: status de reasoning/planning/execution/
  evaluation/learning/evolution/adaptation e transições copiadas,
  na ordem do backend, apenas de eventos do trace que declaram
  estágio e status — nenhuma causalidade é inferida.
- Resposta final declarada (sanitizada, truncada por configuração).
- Summaries: trace (eventos/erros/métricas declarados), memória e
  conhecimento (totais declarados), aprendizado (sinais/resultados),
  evolução/adaptação (decisões, adaptações e aplicadas declaradas),
  performance (duração, durações por estágio e métricas declaradas
  do trace) e status do sistema (`GET /health` do contrato #103).
- Navegação para Execution Dashboard, Trace, Memory, Knowledge,
  Learning, Evolution, History, System Status e nova Consulta.
  A Query Interface (#105) oferece o link após criar a execução.

## Princípios

- Backend é a source of truth; o dashboard não duplica lógica,
  não infere estados inexistentes e não fabrica contagens: sem
  declaração da API, a seção diz isso explicitamente.
- API Client é a única camada de comunicação (sem `fetch` na view,
  sem storage, sem `innerHTML`); renderização só com `textContent`.
- Escopo `read` refletido da #104 (rota `cognitive` registrada);
  sem escopo, nenhuma chamada é feita. 401/403 em qualquer seção
  limpa todos os dados consolidados.
- Seção secundária que falha gera estado **partial** nomeando as
  seções afetadas; falha da execução gera error/unavailable.
  Estados: idle/loading/running/partial/completed/failed/
  unavailable/error/unknown.
- Refresh manual e atualização automática limitada (polling
  sequencial configurável) somente com status não terminal
  declarado; para em terminal, ao sair da rota ou ao esgotar o
  orçamento.
- Acessibilidade: status nunca só por cor (marca + palavra),
  `role=status/alert`, `aria-live`, barra de progresso rotulada,
  alvos ≥44px, responsivo e `prefers-reduced-motion`, sobre os
  tokens da #101. Progressive disclosure: summaries aqui, detalhe
  nas views próprias (#106–#110, #114).

## Configuração (frontend, sem segredos)

`cognitivePollIntervalMs`, `cognitivePollMaxAttempts`,
`cognitiveAnswerMaxLength`, `cognitiveSummaryMaxLength`,
`cognitiveMaxTransitions`, `cognitiveMaxMetrics` — guardrails de
exibição/atualização validados no shell; chave com aparência de
segredo é rejeitada.

## Gate declarado

`src/ui_cognitive_dashboard/` cataloga os tópicos da issue;
ready exige declaração fresca com aprovação independente,
validação #105–#110/#114/#115 e compatibilidade V1.27–V1.30.
Vazio = "insufficient data". API `/api/v1/ui-cognitive-dashboard/*`
(read nos GET, execute no POST) e CLI
`scripts/ui_cognitive_dashboard_report.py` (exit 0 só ready).
