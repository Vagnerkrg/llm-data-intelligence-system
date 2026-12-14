# Telemetry policy runbook (issue #135)

## What this is
Declared policy for logs/metrics/traces: catalog, cardinality
budgets, sampling, retention, pipeline order and correlation.
Runtime observability (SLOs, dashboards, `/metrics`) is #159.

## Check the declared policy
```bash
python scripts/telemetry_report.py            # summary
python scripts/telemetry_report.py catalog    # one section
```
Exit 0 only when the verdict is `ok`; exit 2 for
`insufficient data` or `violations` (honest by design).

## Declare signals and pipeline
Via `LLM_TELEMETRY_SIGNALS` / `LLM_TELEMETRY_PIPELINE` (JSON) and
`LLM_TELEMETRY_MAX_CARDINALITY_PER_METRIC` /
`LLM_TELEMETRY_MAX_TOTAL_SERIES`. See `src/telemetry/config.py`
for examples. API: `GET /api/v1/telemetry/dashboard|report`
(read scope), `POST /api/v1/telemetry/assess` (execute scope).

## Rules that bite
- No signal without owner and purpose.
- Secrets/PII fields and unbounded labels are rejected.
- Redact and sample before export; bounded queue mandatory.
- Sampled traces keep error traces.
- Retention is declared; ceilings need justification to exceed.
