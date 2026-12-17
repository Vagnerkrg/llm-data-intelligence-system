# UI Architecture & User Experience — Visão consolidada (V1.31, #113)

> Estado honesto: esta consolidação descreve a implementação das issues
> #101–#112, já mergeadas na main (PRs #343–#357). Onde houver divergência
> entre documentação e código, o código é a fonte de verdade e a
> documentação deve ser corrigida na mesma entrega. Lacunas conhecidas
> estão listadas no fim — nenhum contrato foi inventado para escondê-las.

## Princípios
Backend é a source of truth; UI API-first; nenhuma lógica cognitiva nem
regra de negócio duplicada na UI; nenhum acesso direto a banco ou a
componentes internos; API Client como única camada de comunicação;
security by design; data minimization; progressive disclosure;
transparência técnica; acessibilidade e responsivo por padrão; design
system consistente; reuso de componentes; arquitetura cognitiva
observável; tratamento seguro de erros.

## Arquitetura
```
User → UI Application (Shell, Pages, Components, State, API Client,
Design System) → API / UI Contract → Backend API → Application Layer →
Agent Runtime → Cognitive Architecture
```
- **Application Shell** (#102): header, navegação Consulta/Execução/
  Histórico/Status, status global, regiões de erro/notificação, skip
  link, hash routing com fallback e not-found dentro do shell.
- **Component/Page/Navigation Architecture** (#101/#102): páginas
  Query, Execution, History, System Status; hierarquia shell →
  primitivos → execução/trace; rota ativa via `aria-current`.
- **State Management** (#101): fonte única — server state, URL state e
  estado efêmero; regiões em idle/loading/empty/success/partial/stale/
  error. Sem web storage para dados sensíveis.
- **API Client** (#103): única camada HTTP; timeout/cancelamento;
  retry só em GET idempotente (`ask()` nunca repete); correlation id;
  erros normalizados com mensagem segura; resposta fora do contrato é
  erro `contract`, nunca dado adivinhado.
- **Authentication/Authorization** (#104): estados de sessão, modos
  session (cookie httpOnly), api-key transitório só em memória e OIDC
  via provedor injetado; guards por escopo (execute/read); 401 ≠ 403;
  backend autoritativo, UI apenas reflete.

## Estados e modelos
- **Execution State Model**: created → queued → running →
  succeeded/failed/cancelled (dashboard #106, polling limitado só em
  status não terminal).
- **Cognitive State Model / Pipeline**: Reasoning → Planning →
  Execution → Evaluation → Learning → Evolution → Adaptation →
  Improved Execution; estado sempre textual (marca + palavra), nunca
  só cor.
- **Error/Loading/Empty/Partial/Unavailable** (#111): estados distintos
  com copy fixa segura; retry manual limitado; partial mantém dados
  visíveis e rotulados; mensagem interna/stack/segredo nunca exibidos.
- **Status Indicators**: marca + palavra em todas as views.

## Design System
Tokens como fonte única (#101, contraste AA verificado por teste),
tipografia do sistema (offline on-premise), espaçamento base 4, grade,
semântica de cor success/warning/error/neutral/active/disabled/info,
variantes de button/input/card/badge/alert/dialog/table/timeline/
trace/loading/error/navigation. Novos componentes consomem os tokens;
nenhuma paleta nova.

## Views e fluxos do usuário
- **Query Interface** (#105): como iniciar uma consulta — validação UX,
  submit via API Client, `execution_id` capturado, redirect para o
  dashboard; histórico recente só em memória.
- **Execution Dashboard** (#106): como acompanhar uma execução —
  status, ciclo de vida, pipeline, resposta, metadados sanitizados.
- **Cognitive Trace** (#107): como interpretar o trace — eventos na
  ordem exata do backend, agrupados por estágio, sem causalidade
  inferida; detalhes com metadata sanitizada.
- **Memory/Knowledge** (#108) e **Learning/Evolution** (#109): somente
  leitura do contrato público; relevância/origem/timestamp só quando
  declarados; a UI não executa adaptações nem aprova operações.
- **Execution History** (#110): paginação/filtro/busca no backend;
  sem endpoint de listagem, estado *unavailable* honesto.
- **Fluxo de execução**: Query → Reasoning → Planning → Execution →
  Evaluation → Learning → Evolution → Adaptation → Improved Execution.
- **Observabilidade**: Execution → Execution Trace → API → Cognitive
  Trace UI. **Segurança**: User → Authentication → Authorization →
  Protected API → UI.
- **Error recovery**: retry limitado em leitura, refresh manual,
  partial com dados rotulados, 401 volta ao login preservando rota
  interna, 403 mantém sessão.
- **Navigation flows**: cross-links dashboard ↔ trace ↔ memory ↔
  knowledge ↔ learning ↔ evolution ↔ history, sempre por
  `execution_id`.

## Responsivo e acessibilidade
Breakpoints 480/768/1024/1280; WCAG 2.2 AA: skip link, landmarks,
labels ligados, `aria-live`/`aria-busy`, foco visível, alvos ≥44px,
`prefers-reduced-motion`, teclado completo.

## Segurança e proteção de dados na UI
Nenhum segredo em bundle/configuração/URL/storage; configuração
externalizada validada com rejeição de chave com aparência de segredo;
renderização só via `textContent` (sem `innerHTML`); conteúdo/metadata
sanitizados, valores com aparência de segredo e e-mails omitidos;
truncamento sempre declarado na tela.

## Configuração e testes
`frontend/config.example.json` sem segredos (baseUrl relativo/HTTPS sem
credenciais). Estratégia: testes unitários por camada sob Node com
transporte falso + suíte de integração #112 (fluxo completo, auth,
erros, retry, propagação de ids, estáticos de acessibilidade). Como
executar/testar: servir `frontend/` estático (SaaS ou on-premise
offline, sem build) e rodar os testes do repo; validar contra backend
real antes de declarar prontidão.

## Índice por módulo
architecture/design-system (#101), application-shell (#102),
api-client (#103), authentication-authorization (#104),
query-interface (#105), execution-dashboard (#106),
cognitive-trace (#107), memory-knowledge (#108),
learning-evolution (#109), execution-history (#110),
error-loading-states (#111), integration-testing (#112) — todos em
`docs/ui/`. Runbook: `docs/ui/runbook.md`.

## Lacunas honestas conhecidas
1. Backend não publica listagem de execuções → History *unavailable*.
2. Backend não publica sessão/login/OIDC → provedor injetado pela
   implantação; sem ele, UI honestamente não autenticada.
3. Contrato de Knowledge sem campo de conteúdo dedicado.
4. Cancelamento de execução não publicado → botão oculto.
5. README/roadmap/maturity dashboard/engineering checkpoint: tópicos
   do gate ainda não declarados; atualizar com números verificados
   antes de qualquer declaração de cobertura.
6. Servir `frontend/` estático nas rotas reais segue na issue #257.
