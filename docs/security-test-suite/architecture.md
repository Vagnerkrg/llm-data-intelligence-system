# Security Test Suite (issue #99)

Cross-boundary validation of Authentication (#92), Authorization (#93),
API Input Security (#94), Secrets & Configuration Security (#95), Data
Protection & Secure Logging (#96), Audit Trail (#97) and Tool &
Cognitive Governance (#98). Unit tests stay with each module; this
suite proves the boundaries compose and cannot be bypassed.

## Critical scenarios
- No credentials / invalid credentials → generic 401, auditable event,
  no credential material in events.
- Authenticated user + DENY policy → generic 403 + audit event with
  correlation id; deny-by-default and least privilege hold.
- Malicious/invalid input (malformed, oversized, invalid types/values,
  nested, Unicode attacks) → rejected, sanitized error (path + code).
- Secret through application → REDACTED in log, trace, error and API
  response; hardcoded-secret scan findings carry rule + line only.
- Sensitive action → allow / deny / require approval; forbidden and
  bypass attempts (unknown tool, forged/reused receipt) → denied.
- Full pipeline: authenticate → authorize → validate input → govern →
  consume receipt → audit, with one correlation id and no secret in
  any event, log line, trace or stored audit record.

## Gate and runbook
`src/security_suite/` catalogs the required scenarios from the issue
criteria. Declare results only from an actual run
(`python -m unittest discover` / full suite in a clean clone), with an
approver different from the declarant. `scripts/security_suite_report.py`
exits 0 only when the gate is ready, 2 otherwise ("insufficient data"
when nothing is declared). Ready is declared evidence, not proof that
no bypass exists; rerun the suite on every security-relevant change.
