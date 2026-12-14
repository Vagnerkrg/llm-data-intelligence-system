# V1.32 Final Integration & Release (#164)

## Purpose
Tie the V1.32 capabilities together behind one honest release
gate. The catalog declares where each module lives today (merged,
in PR, in staging); evidence decides readiness.

## Checklist per module
`implemented`, `tests_passing`, `ci_green`, `merged`,
`docs_updated` — each needs fresh evidence (default max age 30
days). Unknown or stale evidence never counts as passing.

## Gate
READY only when: coverage >= declared minimum (default 80%),
every critical module passes every checklist item, and zero open
critical blockers. Otherwise NOT READY; low coverage reports
reason "insufficient data".

## Rollout / rollback
Declared plan: preflight -> tag -> staging -> canary -> full ->
post-release checks. Rollback redeploys the previous tag and
requires human approval; undeclared thresholds are reported as
"insufficient data". This module executes nothing.

## API / CLI
- `GET /api/v1/release/{catalog,evaluate,gate,dashboard,rollout,notes}`
- `GET /api/v1/release/reports/{summary,checklist,blockers,rollout,notes}`
- `POST /api/v1/release/{evidence,blockers}` (execute scope)
- `python scripts/release_report.py [--report NAME]` — exit 0
  only when READY, 2 otherwise.

## Configuration
`LLM_RELEASE_VERSION`, `LLM_RELEASE_DATA_DIR`,
`LLM_RELEASE_EVIDENCE_MAX_AGE_DAYS`, `LLM_RELEASE_MIN_COVERAGE`.
