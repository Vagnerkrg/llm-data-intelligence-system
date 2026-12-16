# API Client Layer (issue #103)

Camada única de comunicação HTTP da UI sobre o contrato público
V1.29 e a baseline de segurança V1.30. Componentes e páginas consomem
modelos de domínio tipados; nenhum componente chama `fetch` direto.
A única exceção é o bootstrap de `config.json` no Application Shell
(#102), anterior à existência do cliente e sem dados de negócio.

O mesmo cliente serve ao SaaS e ao on-premise: JavaScript vanilla, sem
build e sem dependências, `apiBaseUrl` relativo por padrão ou
`https://` externalizado. Nenhum provedor pago é assumido.

## Arquitetura

```text
UI Component → UI State → API Client → HTTP Transport
             → API / UI Contract (V1.29) → Backend API
```

- `frontend/api-client.js`: cliente, transporte `fetch` padrão,
  request builder, response parser, normalização e mapeamento de erro.
- `frontend/api-client.d.ts`: interface e modelos tipados.
- Transporte injetável (`transport(request)`) para testes e futuros
  ambientes; o cliente não conhece implementação interna do backend.
- Shell (#102) instancia o cliente em `state.apiClient` a partir da
  configuração externalizada e liga loading/erro globais aos hooks.

## Configuração

`baseUrl`/`apiBaseUrl` (relativo ou HTTPS, sem credenciais, query ou
fragmento), `healthUrl`, `apiVersion`, `timeoutMs` e política de retry
são validados. Qualquer chave com aparência de segredo na configuração
é rejeitada. `config.example.json` contém somente valores públicos.

## Autenticação e autorização

O cliente não cria, persiste nem registra credencial. Um
`authProvider` injetado pode fornecer somente os headers do contrato
(`Authorization` ou `X-API-Key`) a partir de sessão `httpOnly` ou
estado em memória; valores nunca entram em erro, hook, log ou modelo.
No shell atual a autenticação é por cookie same-origin e o estado de
autorização é desconhecido até a issue própria de autenticação.

Se o provedor declarar `authenticated:false`, `canRead:false`,
`canExecute:false` ou escopos insuficientes, o cliente bloqueia antes
do HTTP. Caso contrário, o backend continua autoritativo: 401 vira
erro `authentication` e 403 vira `authorization`, com callbacks para o
estado da UI e mensagem segura, sem revelar política interna.

## Requests, correlation e lifecycle

- `X-Correlation-ID` em toda requisição; em `ask()` o mesmo id também
  vai em `options.metadata.correlation_id`, campo que o backend V1.29
  já usa para preservar a correlação na execução.
- `X-Execution-ID` nas leituras de uma execução; o id também é
  preservado nos modelos e erros normalizados.
- Headers de resposta expostos apenas por allowlist segura
  (`content-type`, `retry-after`, correlation/execution/request id).
- Hooks `onRequestStart`, `onRequestEnd`, `onLoadingChange`,
  `onError`, `onAuthenticationError` e `onAuthorizationError` ligam o
  cliente ao estado global sem acoplar componentes ao transporte.
- Timeout por requisição com `AbortController`; cancelamento externo
  por `AbortSignal` é distinguido de timeout.
- Retry somente em GET idempotente para rede/timeout/429/502/503/504,
  com backoff limitado e respeito a `Retry-After`. `ask()` nunca é
  repetido automaticamente, para não duplicar execução.

## Métodos e contrato real

| Método | Contrato |
|---|---|
| `ask()` | `POST /api/v1/ask` |
| `getExecution()` | `GET /api/v1/executions/{id}` |
| `getExecutionTrace()` | `GET /api/v1/executions/{id}/trace` |
| `getCognitiveState()` | `GET /api/v1/executions/{id}/cognitive-state` |
| `getMemory()` | `GET /api/v1/executions/{id}/memory` |
| `getKnowledge()` | `GET /api/v1/executions/{id}/knowledge` |
| `getLearning()` | `GET /api/v1/executions/{id}/learning` |
| `getEvolution()` | `GET /api/v1/executions/{id}/evolution` |
| `getSystemStatus()` | `GET /health` |
| `getExecutions()` | **não suportado pelo contrato V1.29 atual** |

A auditoria da V1.29 confirmou que não existe endpoint de listagem de
execuções. Por isso `getExecutions()` existe na interface, mas rejeita
com `EXECUTIONS_LIST_UNSUPPORTED` e não chama rota inventada nem
fabrica histórico. Quando o backend publicar a listagem, basta
configurar `executionsListPath` (caminho relativo validado) ou atualizar
o catálogo do cliente na mesma entrega do contrato.

## Modelos e erros

Modelos normalizados: Execution, Execution Trace, Cognitive State,
Memory, Knowledge, Learning, Evolution, System Status e API Error.
Resposta fora do contrato (id ausente, status desconhecido, JSON
inválido) vira erro `contract`, nunca dado adivinhado. Campos com
aparência de segredo são removidos de metadata/detalhes.

`ApiClientError` expõe `kind`, `code`, `status`, mensagem segura em
pt-BR, correlation/execution id, detalhes sanitizados, `retryable` e
número de tentativas. Categorias: validation, authentication,
authorization, not_found, conflict, rate_limit, timeout,
infrastructure, network, cancelled, contract e unexpected. Erros de
validação preservam apenas localização/tipo/mensagem de cada campo.

## Gate declarado

`src/ui_api_client/` expõe `/api/v1/ui-api-client/*` e a CLI
`scripts/ui_api_client_report.py`. Sem declaração, o gate responde
"insufficient data". Ready exige todos os tópicos da issue com
evidência, validações #101/#102/V1.29/V1.30 declaradas, aprovação
independente e frescor. Ready não prova que uma UI implantada é segura
nem que operações fora do contrato existam.
