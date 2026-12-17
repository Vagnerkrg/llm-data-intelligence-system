# ADR-019-063 — UI Integration Test Suite (#112)

## Contexto

As camadas da UI (#101–#111) têm testes próprios, mas nenhum cenário
provava o fluxo completo entre shell, autenticação/autorização, API
Client, views cognitivas e estados de erro/loading.

## Decisão

- Suíte de integração em `tests/test_ui_integration/` executando as
  camadas reais do frontend sob Node, com fixtures/mocks
  determinísticos do contrato público V1.29 (`fixtures.js`): transporte
  falso que só responde às rotas declaradas, provider de autenticação
  mock e payloads por domínio. Sem rede, sem credencial real, sem
  acesso a backend interno.
- Cenários: execução completa, falha/retry/timeout, autenticação,
  autorização (401 ≠ 403), estados, propagação de
  `execution_id`/`correlation_id`, contrato, sanitização, regressão
  de lifecycle/polling e checks estáticos de acessibilidade e
  responsivo.
- Gate de evidência declarada em `src/ui_integration/` (catálogo dos
  tópicos da issue, validações #101–#111/V1.29/V1.30, aprovação
  independente, frescor; vazio = `insufficient data`), API
  `/api/v1/ui-integration/*` read/execute e CLI de relatório.

## Consequências

- Regressões cross-layer aparecem sem subir backend nem navegador.
- A suíte não prova backend ao vivo, navegador, leitor de tela ou
  dispositivo real; essas validações só entram no gate com evidência
  declarada na integração.
- Provider-neutral, stdlib, custo 0.0; compatível com SaaS e
  on-premise offline.
