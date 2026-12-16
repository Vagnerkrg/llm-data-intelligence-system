# UI Architecture — LLM Data Intelligence System (issue #101)

Blueprint da V1.31. A UI é um cliente fino e desacoplado: consome
exclusivamente os contratos públicos da V1.29 e respeita
Authentication, Authorization e Security & Governance da V1.30.
Backend é a fonte da verdade; a UI nunca importa módulos internos,
nunca acessa banco e nunca duplica regra de negócio.

## Diagrama

```text
User
  ↓
UI Application
├── Pages            (Query, Execution, History, System Status)
├── Components       (shell, primitives, execution, trace)
├── State            (server state, URL state, ephemeral form state)
├── API Client       (contratos públicos V1.29, correlation id)
├── Authentication   (sessão; credencial nunca no bundle/storage)
└── Design System    (tokens + componentes reutilizáveis)
        ↓
API / UI Contract (V1.29) → Backend API → Application Layer
        → Agent Runtime → Cognitive Architecture
```

O mesmo blueprint serve aos dois produtos: **SaaS** (UI hospedada,
login por conta) e **on-premise** (UI estática servida junto da
instalação local). Nada no blueprint depende de provedor pago.

## Boundaries

- UI só fala HTTP com a API pública; sem imports do backend, sem
  acesso a banco, sem lógica cognitiva no cliente.
- Toda decisão de autorização é do backend; a UI apenas reflete
  (esconde/desabilita) e trata 401/403 com mensagem segura.
- Informação sensível nunca é exibida: erros mostram mensagem
  genérica + código da execução/correlation id, nunca stack, chave
  ou detalhe interno.
- Detalhe técnico por divulgação progressiva: resposta primeiro,
  trace/memória/conhecimento/aprendizado/evolução em painéis
  expansíveis.

## Páginas e navegação

| Página | Rota | Propósito |
|---|---|---|
| Query | `/` | fazer a pergunta |
| Execution | `/executions/{id}` | progresso, resposta, trace |
| History | `/history` | execuções anteriores |
| System Status | `/status` | health/readiness (somente leitura) |

Mapa de navegação: Query → Execution (ao criar) → History (voltar à
lista) → Execution; System Status acessível sempre pela navegação
principal. Shell: skip link, navegação principal, header, conteúdo
principal (`main`) e área de status (`aria-live`).

## Componentes

- Shell: `app_shell`, `navigation`, `header`, `status_area`.
- Primitivos (Design System): button, input, textarea, select,
  checkbox, card, badge, alert, dialog, table, timeline, skeleton,
  spinner, empty_state, error_state.
- Execução: execution_header, execution_status, cognitive_pipeline,
  cognitive_trace, answer, memory_panel, knowledge_panel,
  learning_panel, evolution_panel.
- Trace: trace_step, trace_connector, stage_duration,
  confidence_indicator.

Cada componente tem responsabilidade única, recebe dados por
propriedades tipadas do contrato público e é testável isolado.

## Estado

Fonte única por tipo de estado, sem duplicação:

- **Server state**: respostas da API em cache por chave
  (ex.: `execution:{id}`), com frescor declarado; estado velho é
  marcado `stale`, nunca apresentado como atual.
- **URL state**: página, id da execução, filtros do histórico.
- **Ephemeral state**: texto do formulário e painéis abertos; some
  ao sair, nunca persiste credencial nem pergunta sensível.

Toda região ligada a dados está em exatamente um estado de visão:
`idle`, `loading`, `empty`, `success`, `partial`, `stale`, `error`.

## Comunicação com a API

- Cliente único (`api-client`) sobre os contratos V1.29; componentes
  nunca chamam `fetch` direto.
- Correlation id por requisição; timeout explícito; cancelamento
  com `AbortController` ao sair da página.
- Retry automático só em leitura idempotente (GET) com backoff;
  **nunca** repetir automaticamente a criação de execução (evita
  execução duplicada) — o usuário decide tentar de novo.
- Progresso da execução por polling com intervalo crescente ou
  stream quando o contrato oferecer; parar ao atingir estado final.

## Autenticação e autorização

- Credencial nunca vai no bundle, em `localStorage` ou em URL.
- On-premise: sessão por cookie `httpOnly` + `SameSite` servida pelo
  próprio backend (BFF); enquanto só houver API key, ela fica só em
  memória da aba, mascarada, apagada ao sair/recarregar.
- SaaS: login da conta (OIDC authorization code + PKCE) com sessão
  `httpOnly`; o app de celular usa o mesmo contrato.
- Escopos read/execute refletidos na UI (ações de escrita somem para
  leitura), mas o backend continua autoritativo: 401 pede login de
  novo; 403 mostra "sem permissão" sem revelar política interna.

## Erros, loading e vazio

- Loading explícito: skeleton no formato do conteúdo + texto de
  status em `aria-live="polite"`; nunca tela em branco.
- Vazio é estado próprio com próximo passo ("Nenhuma execução ainda
  — faça a primeira pergunta"), diferente de erro.
- Erro seguro: o que aconteceu em linguagem simples, o que fazer e
  o código da execução; sem detalhe interno. Erro parcial mostra o
  que chegou e marca o que faltou.

## Modelo de estado da execução

`created → queued → running → succeeded | failed | cancelled`
(cancelamento possível antes do fim; estados finais não transicionam).
A UI só exibe transições válidas vindas do backend; estado
desconhecido é tratado como erro de contrato, não adivinhado.

## Modelo de estado cognitivo

Estágios: understanding, planning, retrieval, reasoning,
tool_execution, evaluation, learning, evolution. Cada estágio:
`pending`, `active`, `completed`, `skipped` ou `failed`. O pipeline
é uma lista ordenada acessível (não só cor): símbolo + texto por
estágio, `aria-current="step"` no ativo. Trace detalhado fica em
painel expansível com duração e confiança quando o contrato enviar;
sem dado, mostra "sem dados", nunca número inventado.

## UX principal

Query → Execution Created → Execution Progress → Cognitive Pipeline
→ Result → Trace → Memory / Knowledge → Learning → Evolution.

Princípios: API-first; backend fonte da verdade; componentes com
responsabilidade clara; loading explícito; erro seguro; acessível e
responsivo por padrão; linguagem visual consistente; complexidade
visível sem sobrecarregar; Design System reutilizável e testável;
pronto para nuvem futura sem retrabalho.

## Responsivo

Breakpoints: sm 480, md 768, lg 1024, xl 1280 px. Grade de 12
colunas no desktop, 4 no mobile; navegação vira topo abaixo de md;
alvos de toque ≥ 44 px; nada depende de hover.

## Acessibilidade (baseline WCAG 2.2 AA)

Landmarks e skip link; foco visível sempre; ordem de tabulação
lógica; labels e `aria-describedby` em campos e erros; status nunca
só por cor (texto + símbolo); contraste de texto ≥ 4.5:1 verificado
por teste sobre os tokens; `prefers-reduced-motion` respeitado;
tabelas com `caption` e `th scope`; diálogos com foco preso e
retorno de foco; anúncios de progresso via `aria-live` sem roubar
foco.

## Estrutura de pastas do frontend

```text
frontend/
├── design-system/   tokens.css, tokens.json
├── preview/         shell estático de referência (#101)
└── src/
    ├── app/         shell e rotas
    ├── pages/       Query, Execution, History, System Status
    ├── components/  primitivos + execução + trace
    ├── api-client/  contratos V1.29
    ├── state/       server/URL/ephemeral
    └── auth/        sessão (sem credencial persistida)
frontend/tests/      unitários, acessibilidade, contrato
```

## Testes e documentação do frontend

- Unitário por componente (estados idle/loading/empty/success/error).
- Acessibilidade automatizada (axe ou equivalente) + navegação só
  por teclado nos fluxos principais.
- Contrato: fixtures gravadas das respostas V1.29; mudança de
  contrato quebra o teste, não o usuário.
- Tokens: contraste e sincronia CSS/JSON/código verificados por
  teste (já nesta issue).
- Documentação: este blueprint + `design-system.md`; cada página
  nova documenta estados e acessibilidade antes de implementar.

## Compatibilidade

- V1.29: só contratos públicos de API/UI; nenhum endpoint interno.
- V1.30: autenticação/autorização/governança respeitadas; a UI não
  cria caminho de bypass nem expõe informação sensível.

Estado honesto: isto é o blueprint e um shell estático de
referência. As páginas funcionais são as próximas issues da V1.31;
nada aqui afirma uma UI pronta.
