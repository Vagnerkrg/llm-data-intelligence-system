# Automação de deployment — arquitetura (issue #126)

Fluxo: Git → CI → Build → Security → Registry → Development → Validation →
Staging → Validation → Approval → Production → Health → Observability.

Este módulo implementa a mecânica segura desse fluxo como plano auditável:
idempotência, dry-run (padrão), trava por ambiente, aprovação de production,
pré/pós-checks declarados, retry limitado, timeout configurável,
cancelamento e rollback para a previous known good. A execução real segue
no pipeline existente; nada aqui contata nuvem ou registry.

## Runbook rápido
1. `POST /api/v1/deployment-automation/plan` com digest imutável e artefato validado.
2. Conferir o plano e os passos de rollback retornados.
3. `POST /deployments/{key}/dry-run` com evidências de health/smoke.
4. Emergência: `POST /deployments/{key}/cancel`; rollback usa o plano retornado.
5. `python scripts/deployment_automation_report.py` (exit 2 = sem dados).
