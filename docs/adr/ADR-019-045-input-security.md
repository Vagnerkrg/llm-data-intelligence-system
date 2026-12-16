# ADR-019-045 — API input security middleware (issue #94)

## Context
Authentication (#92) and authorization (#93) baselines exist, and
FastAPI/Pydantic validates request schemas. Issue #94 asks to harden
API inputs: size, nesting, collections, query/path/header limits,
malformed JSON, Unicode handling and sanitized errors, before the
application layer and without duplicating business rules.

## Decision
Add a pure-ASGI `InputSecurityMiddleware` (`src/input_security`),
registered in `app.py` inside the security-headers middleware so
rejections still carry security headers. It enforces explicit,
configurable limits (`LLM_INPUT_SECURITY_*`): body and JSON size,
query parameter count/value length, path and header value length,
and for JSON bodies malformed-JSON rejection plus structural
validation (depth, collection size, total nodes/amplification,
string length, forbidden control/bidi characters, finite numbers,
known-good types only). Errors use the sanitized `{"error": {...}}`
envelope with a stable code and never echo request content.

## Consequences
Oversized or malformed input is rejected fail-closed before routing,
schema validation and the Agent Runtime. Valid input is never mutated
(normalization is opt-in via `sanitize_string`). Multipart uploads
are bounded by the body limit only. This does not prove every
endpoint schema was individually reviewed; the issue stays open
(`Refs`, not `Closes`) until that proof exists.
