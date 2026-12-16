# ADR-019-050 — Security Test Suite

Status: proposed (staging, issue #99)

## Decision
Security controls from #92–#98 are validated by a cross-boundary test
suite (`tests/test_security_suite/`) exercising the critical scenarios
of the issue end to end: no/invalid credentials → generic 401;
authenticated but unauthorized → generic 403 plus audit event;
malicious input → rejected with a sanitized error; secrets → redacted
in logs, traces, errors and API responses; sensitive actions → policy
evaluation allow / deny / require approval; bypass attempts (unknown
tool, forbidden operation, forged/reused/mismatched receipt,
unauthenticated context) → denied. A declared-evidence gate
(`src/security_suite/`) catalogs every required scenario and is ready
only with a fresh, independently approved declaration that all
scenarios and the full suite passed; empty is "insufficient data".
Stdlib only, provider-neutral, cost 0.0, fake values only in tests.

## Consequences
The gate records declared evidence; it never runs tests and ready does
not prove no bypass exists. The suite imports the #92–#98 modules, so
it integrates after them, and the full repository suite must pass in a
clean clone before the PR is opened.
