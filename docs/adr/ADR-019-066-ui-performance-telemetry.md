# ADR-019-066 — UI Performance & Telemetry

Status: proposto (staging da issue #115, aguardando integração).

## Contexto

A UI (#101–#114) não media startup, navegação, latência de API/query,
carregamento das views nem taxas de erro/retry/timeout/cancelamento.
A issue #115 pede essa camada sem expor dados sensíveis, sem depender
da infraestrutura interna e sem que falha de telemetry afete a
aplicação. Não há orçamento para serviço pago de observabilidade e
nenhum endpoint de telemetry está publicado no contrato.

## Decisão

- Camada vanilla `frontend/telemetry.js`, sem build/dependências,
  compatível com SaaS e on-premise offline.
- **Desabilitada por padrão**; habilitação e sampling são configuração
  explícita do frontend. Produção sem taxa declarada usa 10%.
- Eventos construídos por **allowlist fechada**: query, prompt,
  resposta, segredos, credenciais, tokens, headers, URLs e metadata
  livre nunca entram; paths viram templates; erros só com
  categoria/status; correlação só por `correlation_id`/`execution_id`
  opacos.
- Medições reais apenas: Navigation/Resource/Paint Timing,
  `PerformanceObserver` (LCP/CLS) e hooks do API Client (#103).
  Taxas são `null` sem amostras — nenhum número inventado.
- Fila e batch limitados; transporte **injetado pela implantação** —
  nenhum endpoint inventado. Sem transporte, diagnóstico declara isso.
- Failure isolation total: transporte, relógio ou RNG quebrados são
  contados/ignorados, nunca propagados à UI.
- Gate declarado `src/ui_telemetry/` (55 tópicos, aprovação
  independente, vazio = "insufficient data") no padrão das issues
  #101–#114; o gate não recebe eventos nem prova privacidade runtime.

## Consequências

- Regressões de performance ficam detectáveis por thresholds de
  requisição/página lenta e diagnósticos, sem custo de provedor.
- Retry interno do API Client não emite hook, então a taxa de retry
  cobre o retry registrado pela UI (`recordRetry`); declarar isso é
  preferível a fabricar o número. Se o cliente publicar hook de
  retry, a fiação é aditiva.
- Coleta real em produção depende de a implantação injetar transporte
  e habilitar a configuração — decisão operacional explícita.
