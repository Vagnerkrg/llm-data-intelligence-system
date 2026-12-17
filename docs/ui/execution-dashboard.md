# Execution Dashboard — issue #106

O dashboard apresenta uma execução a partir do `execution_id`
capturado pela Query Interface (#105) ou presente na rota
`#/execution/<execution_id>`. Ele consome somente os modelos
públicos do API Client (#103):

1. `getExecution(executionId)` →
   `GET /executions/{execution_id}`;
2. `getCognitiveState(executionId)` →
   `GET /executions/{execution_id}/cognitive-state`.

O backend permanece a fonte da verdade. A interface não executa
lógica cognitiva, não chama `fetch` diretamente e não infere
status, progresso, timestamps, duração ou resultado ausentes.

## O que é exibido

- header com `execution_id`, atualização manual e cancelamento
  somente quando o cliente injetado expõe `cancelExecution()`;
- status declarado com marca, texto e tom (nunca só cor);
- resumo com status, duração quando retornada e horário da última
  atualização da tela;
- ciclo de vida criado → em execução → resultado, derivado apenas
  do status declarado;
- pipeline cognitivo nos estágios do contrato #103, com estado
  textual por estágio;
- progresso apenas como quantidade de estágios explicitamente
  marcados como concluídos pelo backend;
- resposta final quando retornada;
- horários de criação/início/fim formatados em pt-BR quando
  válidos, `correlation_id` e metadados sanitizados;
- navegação para trace, memória, conhecimento, aprendizado e
  evolução da mesma execução.

Metadados com nomes ou valores com aparência de segredo são
omitidos. Mensagem/detalhes internos de erro do backend não são
copiados para o modelo do dashboard; em falha, a tela mostra texto
fixo sanitizado e, quando seguro, código/correlação.

## Estados

O controlador distingue `idle`, `loading`, `running`, `partial`,
`completed`, `failed`, `timeout`, `unavailable`, `not_found`,
`error` e `unknown`. Status futuros/desconhecidos têm fallback
textual e não disparam polling.

Se a execução carrega mas o estado cognitivo falha, o dashboard
fica `partial`: mantém os dados reais da execução e informa que o
pipeline está indisponível. Se uma atualização posterior falha de
forma transitória, o último estado declarado permanece visível como
parcial, sem substituição por dados inventados. Erros 401/403
limpam os dados da execução; 404 vira `not_found`.

## Polling e cancelamento

Polling só ocorre para status não terminais declarados
(`created`, `pending`, `queued`, `running`). Ele é sequencial, sem
sobreposição, com intervalo e orçamento configuráveis:

- `executionPollIntervalMs`: padrão 3000, faixa aceita
  1000–60000;
- `executionPollMaxAttempts`: padrão 40, faixa aceita 0–300.

O polling para em estado terminal, 401/403/404, saída da rota,
`stop()`/`dispose()` ou esgotamento do orçamento. Atualização
manual reinicia o orçamento. Não há polling para execução terminal
nem para status desconhecido.

O contrato atual do API Client (#103) não publica cancelamento de
execução. Portanto nenhum endpoint foi inventado: o botão só
aparece se uma implantação injetar `cancelExecution()` no cliente,
a execução estiver não terminal e a sessão tiver escopo
`execute`. Após cancelamento aceito pelo cliente, o dashboard relê
o estado do backend em vez de presumir o resultado.

## Autenticação e autorização

A rota continua protegida pelo shell/auth (#104). O controlador
também reflete o escopo `read` antes de chamar a API; sem ele,
nenhuma leitura é feita e o resultado é 403 sanitizado. O backend
revalida tudo e permanece autoritativo.

## Acessibilidade e responsivo

- status e progresso têm texto além de cor/marca;
- progresso usa elemento `progress` rotulado;
- pipeline e ciclo de vida são listas ordenadas;
- metadados usam `dl/dt/dd`; horários usam `time[datetime]`;
- botões/links têm alvos mínimos dos tokens #101;
- grade vira uma coluna em telas estreitas;
- renderização usa `textContent`, sem `innerHTML`, storage ou
  credenciais.

## Lacunas honestas

- As rotas de trace/memória/conhecimento/aprendizado/evolução são
  destinos de navegação reservados com retorno ao dashboard; o
  conteúdo detalhado pertence às issues seguintes.
- Cancelamento depende de suporte futuro/explícito do backend e
  do API Client.
- A validação contra backend real, teclado/leitor de tela e
  responsivo em navegador ainda precisa ser declarada no gate com
  aprovador independente durante a integração.
