# ADR-019-036 — Automação segura de deployment (issue #126)

## Contexto
A #137 define a estratégia de release/promoção. Faltava a mecânica segura de
executar um deployment: sem duplicar, sem conflito, sem produção sem aprovação.

## Decisão
- Plano idempotente por chave hash(ambiente|digest|commit): reexecutar não duplica.
- Dry-run por padrão; execução real continua no pipeline CI/CD existente (#123/#190).
- Somente artefatos validados e imutáveis (digest sha256) são promovíveis;
  production exige validação prévia em staging e aprovação de pessoa diferente
  do solicitante, com change_id.
- Trava de concorrência por ambiente; retry limitado; cancelamento auditado.
- Rollback planejado apenas para previous known good com digest válido.
- Sucesso só com evidência declarada de health + smoke; sem evidência, nunca
  declara sucesso. Store JSONL append-only, stdlib, provider-neutral, custo 0.

## Consequências
Nenhuma nuvem/registry é contatada por este módulo. A integração com o
pipeline é por plano auditável, não por execução direta.
