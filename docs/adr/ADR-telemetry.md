# ADR — Telemetry policy as declared model (issue #135)

## Context
#159 (PR #188) implements runtime observability: SLOs/SLIs,
`/ready`, `/metrics`, dashboards, alerting. What was missing is the
*policy* governing telemetry production: which signals may exist,
label cardinality budgets, sampling, retention, redaction order in
the pipeline, and correlation between logs, traces and metrics.

## Decision
Add `src/telemetry/` as a declared, provider-neutral policy model
(stdlib only, local cost 0.0):

- Signal catalog validation: owner + purpose required; structured
  logs with correlation field; forbidden secret/PII fields;
  high-cardinality labels rejected.
- Cardinality estimated only from declared label sizes; unknown
  stays "insufficient data", never guessed. Budgets are declared.
- Pipeline stages must redact and sample before export; exporter is
  provider-neutral (OTLP/file/stdout/Prometheus text); backpressure
  policy and bounded queue are mandatory; no inline credentials.
- Sampling rates are declared; sampled traces must keep errors.
- Retention declared per signal with policy ceilings; deletion is
  planned only, never executed here.
- Correlation: W3C/B3 propagation declared; logs carry `trace_id`;
  correlation ids are exemplars, never metric labels.

## Consequences
No collector runs and nothing is exported by this module; it is the
contract a future collector/exporter must satisfy. Runtime
collection remains #159's scope.
