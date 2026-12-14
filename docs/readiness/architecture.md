# Production Readiness & Cloud Validation (V1.32 #163)

Checklist provider-neutral de prontidão, avaliado somente a
partir de evidências registradas e frescas.

## Como funciona

1. Registre evidências (CI, operador ou drill) por check e
   ambiente: `POST /api/v1/readiness/evidence`.
2. Consulte o veredito: `GET /api/v1/readiness/evaluate` ou o
   gate `GET /api/v1/readiness/gate`.
3. Relatórios: `summary`, `blockers`, `stale`, `by_category`,
   `checklist` em `/api/v1/readiness/reports/{name}`.
4. CLI para CI: `python scripts/readiness_report.py
   --environment production` (exit 0 só se "ready").

## Regras honestas

- Sem evidência: check "unknown". Evidência além da idade máxima
  (padrão 30 dias): "stale". Cobertura abaixo do mínimo (padrão
  80%): veredito "insufficient data".
- Produção: qualquer blocker aberto reprova. Staging: majors
  abertos são tolerados, blockers não.
- Waiver exige motivo, dono, validade futura e aprovação.

## Configuração

Variáveis `LLM_READINESS_*`: `ENVIRONMENT`, `DATA_DIR`,
`EVIDENCE_MAX_AGE_DAYS`, `MIN_COVERAGE`. Custo local: 0.0.
Nenhuma API de nuvem é chamada.
