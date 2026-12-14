# ADR-019-037 — Production Health & Operational Readiness (#127)

## Contexto
A issue #127 pede modelo de saúde de produção (liveness/readiness/startup/
dependências), métricas operacionais, thresholds de alerta, classificação
de incidente e verificações (smoke, disponibilidade, recuperação),
complementando a observabilidade da V1.28/#159 sem duplicá-la. Sem
orçamento de nuvem paga: tudo local e provider-neutral.

## Decisão
Camada declarada `src/production_health/`: componentes (api, ui,
agent_runtime, cognitive_pipeline, database, storage, external_providers,
observability) com estado healthy/degraded/unavailable/unknown derivado
apenas de observações declaradas e frescas. Readiness é o sinal de
tráfego; gate de prontidão fail-closed (só ready com todos healthy e
cobertura completa). Métricas e thresholds só de amostras declaradas;
findings de alerta nunca enviam notificação. Verificações são planos com
evidência declarada — nada é sondado, executado ou recuperado. Campos com
aparência de segredo são rejeitados. Custo local 0.0.

## Consequências
- Sem observação fresca, o estado é unknown/"insufficient data", nunca
  healthy por suposição; deploy não é "saudável" só porque o processo subiu.
- A fiação com sondas reais (health endpoints existentes) é trabalho de
  integração: o operador/pipeline declara observações a partir delas.
- Alertas acionáveis continuam no canal existente (#145/#159); aqui são
  findings com runbook_link.
