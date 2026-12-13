# ADR-019-009 — FinOps provider-neutral e recommendation-only

Status: accepted (V1.32 #162)

## Contexto

A #162 pede controle, monitoramento e otimização de custos sem
comprometer performance, disponibilidade, segurança ou qualidade.
Não há orçamento para nuvem paga nem preços declarados hoje.

## Decisão

- Camada `src/finops/` em stdlib, sem chamar API de nuvem ou de
  billing. Custos só de valores declarados pelo operador;
  `amount=None` ou budget 0.0 (não declarado) resulta em
  "insufficient data" — nenhum preço é inventado.
- Alocação por ambiente/serviço/categoria/owner; unit economics
  (custo por execução bem-sucedida, por 1K tokens, por job);
  budgets com alerta e forecast linear; anomalias vs mediana;
  regressão de custo entre períodos com causas candidatas
  (deployment, configuração, modelo, arquitetura, scaling).
- Idle detection (instância, banco, cache, worker, storage) e
  cleanup apenas planejado (manual/agendado/expiração), sempre
  com aprovação; produção é protegida por padrão e nunca entra
  em cleanup automático. Nada destrutivo é executado.
- Governança: budget/resource owner, threshold de aprovação,
  workflow estimate → approval → provision control, política de
  exceção documentada, proteções contra scaling/storage/uso de
  IA/workers ilimitados, auditoria JSONL de registros, planos e
  aprovações.
- Tradeoff custo/SLO: com SLO em risco, a recomendação é não
  reduzir capacidade — disponibilidade, latência, confiabilidade,
  segurança e qualidade vencem custo.

## Consequências

Local custa 0.0 de verdade. Quando houver nuvem paga, basta
alimentar registros declarados (ou um coletor futuro) sem mudar
a análise. Compatível com #151/#158/#159/#160 (telemetria e
decisões de scaling podem alimentar custos declarados).
