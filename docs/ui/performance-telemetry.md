# UI Performance & Telemetry (issue #115)

Camada de medição da apresentação (`frontend/telemetry.js`), vanilla e
sem dependências, para SaaS e on-premise offline. Complementa a
Observability da plataforma com métricas da UI, da interação com o API
Client (#103) e da experiência de execução — sem expor dados sensíveis
e sem depender da infraestrutura interna.

## Princípios

- Telemetry **não** é requisito para a aplicação funcionar e falha de
  telemetry nunca quebra a UI (failure isolation em todos os pontos).
- Backend permanece source of truth; métricas representam apenas
  medições reais — taxas são `null` sem amostras, nada é inventado.
- Configuração explícita: **desabilitado por padrão**
  (`telemetryEnabled: false`). Em produção, habilitar sem declarar
  `telemetrySampleRate` aplica sampling de 10%.
- Privacy prevalece sobre granularidade (ver abaixo).
- Desenvolvimento e produção são diferenciados pelo campo
  `environment` em todo evento.

## O que é medido

- **Startup** (`app_startup`): Navigation Timing, ou
  `performance.now()` quando a entrada não existe.
- **Página/rota** (`page_load`, `route_transition`): medidos no shell
  a cada troca de rota, com detecção de página lenta
  (`telemetrySlowPageMs`, padrão 3000 ms).
- **API** (`api_request`): duração e desfecho por requisição via hooks
  `onRequestStart`/`onRequestEnd` do API Client, com detecção de
  requisição lenta (`telemetrySlowRequestMs`, padrão 2000 ms).
- **Query** (`query_submission`): latência do `POST /ask` — somente
  duração/desfecho, nunca o conteúdo da consulta.
- **Views** (`view_loading`): execution, trace, cognitive-state,
  memory, knowledge, learning, evolution e history, mapeadas do path
  normalizado da requisição.
- **Confiabilidade**: contadores e taxas de erro, retry, timeout e
  cancelamento (`diagnostics().rates`), calculados só de amostras
  reais. Retry é registrado via `recordRetry()` (retry manual da UI
  #111; o retry interno do API Client não emite hook — lacuna honesta,
  sem número fabricado).
- **Recursos** (`resource`): agregado de Resource Timing — contagem,
  duração total e maior duração; nomes/URLs de recursos nunca entram.
- **Core Web Vitals** (`web_vital`): FCP (paint timing), DCL/load
  (navigation timing) e LCP/CLS via `PerformanceObserver` quando a
  plataforma expõe. Valores apenas, sem conteúdo.

## Modelo de evento e pipeline

Evento = allowlist fechada: `type`, `environment`, `timestamp`,
`name`, `durationMs`, `value`, `route`, `fromRoute`, `method`,
`path` (template normalizado, ex. `/executions/{id}/trace`),
`operation`, `status`, `errorKind`, `correlationId`, `executionId`,
`slow`, `count`. Qualquer outro campo é descartado na construção.

Fluxo: interação → medição → evento → privacy filter (allowlist) →
fila limitada (`telemetryMaxQueue`, padrão 200; excedente é descartado
e contado) → batching (`telemetryBatchSize`, padrão 20) → transporte
**injetado pela implantação** (`window.__TELEMETRY_TRANSPORT__`).
Nenhum endpoint de telemetry é inventado: sem transporte configurado,
os eventos ficam na fila limitada e `diagnostics()` declara
`transportConfigured: false`. Falha de transporte descarta o lote e
incrementa `flushFailures` — sem retry-storm.

`correlation_id` é preservado dos hooks do API Client e
`execution_id` correlaciona query/views quando presente; ambos só
entram se forem identificadores opacos válidos.

## Privacy

Nunca capturados: texto de query, prompts crus, respostas cruas,
segredos, credenciais, tokens, headers, URLs/hosts, nomes de
recursos, mensagens internas de erro e metadata livre. Paths são
normalizados (host, query string e segmentos identificadores removidos)
e erros contribuem apenas com `errorKind`/`status`. Configuração do
frontend com chave de aparência secreta continua sendo rejeitada pelo
shell.

## Integrações

- **API Client (#103)**: hooks de requisição fiados no shell.
- **Application Shell (#102)**: startup, rota/página, configuração
  externalizada (`telemetry*` em `config.json`).
- **Error Handling (#111)**: error boundary registra `ui_error` só com
  categoria; `recordRetry()` disponível para o retry manual limitado.
- **System Status (#114)**: `diagnostics()` expõe contadores, taxas,
  thresholds, fila e estado do transporte para leitura operacional.

## Gate declarado

`src/ui_telemetry/` registra cobertura declarada dos 55 tópicos da
issue (evidência + aprovação independente + validações #103/#111/#114
e compatibilidade V1.29/V1.30). Vazio = "insufficient data". O gate
não recebe nem armazena eventos de telemetry e não prova precisão de
medição nem privacidade em runtime. API `/api/v1/ui-telemetry/*`
(read/execute) e CLI `scripts/ui_telemetry_report.py` (exit 0 só
quando ready) aguardam fiação na integração.
