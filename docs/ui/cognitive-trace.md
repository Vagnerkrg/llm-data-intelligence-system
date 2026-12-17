# Cognitive Trace Visualization — issue #107

A view apresenta o trace de uma execução a partir do
`execution_id` da rota `#/trace/<execution_id>` (alcançada pelo
Execution Dashboard #106). Ela consome somente o modelo público do
API Client (#103):

- `getExecutionTrace(executionId)` →
  `GET /executions/{execution_id}/trace`.

O backend permanece a fonte da verdade. A interface não executa
lógica cognitiva, não chama `fetch` diretamente, não reconstrói
eventos e não infere causalidade, timestamps ou durações ausentes.

## O que é exibido

- header com `execution_id`, retorno ao dashboard, atualização
  manual e expandir/recolher tudo;
- resumo com status declarado, total de eventos, `correlation_id`
  quando disponível e estado da atualização automática;
- timeline agrupada nos estágios canônicos Reasoning → Planning →
  Execution → Evaluation → Learning → Evolution, sempre presentes
  (estágio sem eventos declarados aparece aguardando, sem eventos
  inventados), seguidos das categorias declaradas sem estágio:
  tool calls, memória, conhecimento, governança, segurança e
  outros eventos;
- eventos na ordem exata retornada pelo backend, com número de
  sequência, tipo, estado textual (concluído/em execução/com
  erro/ignorado/aguardando/desconhecido), horário formatado em
  pt-BR quando válido e duração somente quando declarada;
- seleção de evento com painel de detalhes (estágio, status, tipo,
  horário, duração, `event_id`, `execution_id`, `correlation_id`)
  e metadata sanitizada;
- expansão/colapso de eventos e de grupos, com `aria-expanded` e
  `aria-current` no evento selecionado;
- evento ativo (último evento declarado em execução) destacado no
  resumo;
- erros registrados e métricas declaradas em painéis próprios,
  sem virar eventos reconstruídos.

Metadata com nomes ou valores com aparência de segredo é omitida.
Mensagem interna de erro do backend não é copiada para o modelo da
view; em falha, a tela mostra texto fixo sanitizado e, quando
seguro, código de correlação.

## Estados

O controlador distingue `idle`, `loading`, `ready`, `empty`
(backend sem eventos/erros), `partial` (erros registrados,
truncamento ou atualização transitória falha mantendo o último
trace declarado), `unavailable`, `not_found`, `error` e `unknown`
(status declarado fora do contrato). Erros 401/403 limpam os dados
do trace; 404 vira `not_found`.

## Atualização incremental e traces grandes

Enquanto o status declarado for não terminal (`created`,
`pending`, `queued`, `running`), a view faz polling sequencial e
limitado (`tracePollIntervalMs`/`tracePollMaxAttempts`),
substituindo o snapshot pela resposta mais recente do backend e
preservando seleção/expansão quando o evento continua existindo.
O polling para em estado terminal, 401/403/404, saída da rota ou
esgotamento do orçamento; atualização manual continua disponível.

A janela de renderização é limitada por `traceMaxEvents`
(padrão 500); quando o backend retorna mais eventos, a tela
declara quantos estão sendo exibidos de quantos no total.

## Acessibilidade e responsivo

Estados usam marca + palavra (nunca só cor), botões têm alvo
mínimo de 44px e rótulos acessíveis, a timeline é lista ordenada
com `aria-label`, e o layout empilha timeline/detalhes em telas
menores (1024/768/480px) sobre os tokens do Design System (#101).
