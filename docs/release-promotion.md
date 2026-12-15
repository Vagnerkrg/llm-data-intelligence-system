# Release & Promotion (#137)

Promoção controlada Development → Staging → Production, na
ordem, sem pular ambiente: o mesmo artefato imutável (digest)
é promovido entre ambientes — sem rebuild para production —
com identificador único ligado ao commit e versão declarada.

- Production exige Production Readiness Gate (#136) aprovado
  e aprovação manual registrada; sem um dos dois, bloqueia.
- Estratégias declaradas: rolling, blue/green e canary, com
  timeouts de deployment/rollback e thresholds de health/falha.
- Rollback só para artefato known-good (health/falha dentro dos
  thresholds) e com aprovação; hotfix/emergência seguem o
  mesmo controle mínimo e ficam na trilha de auditoria.
- Segredo no artefato/evidência é rejeitado; sem dado o estado
  é `insufficient_data`, nunca promoção inventada.
- Catálogo declarado/auditável: nenhum deploy real é executado
  por este módulo.

Gaps honestos: registry real, deploy staging/production real,
validação pós-deploy em ambiente real e compatibilidade
ponta a ponta (#125–#136) seguem abertos.
