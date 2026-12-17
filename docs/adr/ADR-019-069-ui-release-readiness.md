# ADR-019-069 — UI Release Readiness & Hardening

## Contexto

A #118 fecha a V1.31: preparar a UI (#101–#117) para release,
demonstração e evolução, sem declarar pronta uma interface que
ainda aguarda integração e validação em navegador real.

## Decisão

Gate declarado `src/ui_release/` com catálogo de tópicos dos
critérios da issue (reviews, pipeline de qualidade, configuração,
performance, views, comportamento de navegador, resiliência/
segurança, findings/dívida, documentação/release), evidência por
tópico, aprovação independente, frescor e compatibilidade com #117
e V1.29/V1.30. Findings são classificados por severidade/status:
crítico/alto não resolvido bloqueia; restante sem classificação
bloqueia. Scanner estático do frontend (regra/arquivo/linha, sem
valores) como guardrail de hardening. Checklists de release/demo,
troubleshooting, rollback e limitações conhecidas documentados em
`docs/ui/release-readiness.md`.

## Consequências

- Release-ready é declaração auditável, não afirmação automática.
- Nenhum segredo entra no gate, no scanner ou nos relatórios.
- Stdlib/provider-neutral, custo 0.0, SaaS e on-premise iguais.
- Ready não prova segurança/acessibilidade em navegador real;
  essa validação continua obrigatória na integração.
