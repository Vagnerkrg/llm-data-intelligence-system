# Compliance, Audit & Governance (#139)

Catalogo declarado e auditavel (sem executar acao real):
evento de auditoria com actor, servico, acao, recurso,
resultado, timestamp, correlation_id e execution_id;
integridade por hash encadeado (adulteracao detectada);
politica allowed/denied com violacao observavel, alerta e
auditoria da violacao; checks automatizados de compliance
(infraestrutura, configuracao, seguranca, acesso, deployment,
dados); gestao de mudancas (infra, aplicacao, config, banco,
seguranca, emergencia); revisoes de acesso privilegiado,
service account, IAM, segredos e producao; governanca de
dados (classificacao, retencao, exclusao, acesso, sensivel);
governanca de IA (acao cognitiva, ferramentas, evolucao
autonoma, adaptacao, modelo, provider externo, human
oversight); retencao definida; segredo rejeitado; sem dado,
`insufficient_data` (nunca inventar).

## Gaps honestos
- Storage/query/export reais, alerta real, revisoes reais de
  acesso e compatibilidade ponta a ponta com #127-#138 em
  ambiente real seguem abertos; nenhuma certificacao buscada.
