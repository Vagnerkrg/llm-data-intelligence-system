# Input security (issue #94)

Flow: external input → `InputSecurityMiddleware` (path/query/header
limits, body-size cap, JSON size + malformed-JSON rejection,
structural validation) → routing → FastAPI/Pydantic schema validation
→ authentication (#92) → authorization (#93) → application layer →
Agent Runtime.

Invalid input is rejected with 400/413/414/422/431 and the sanitized
`{"error": {"code": ..., "message": ...}}` envelope; rejected content
is never echoed or logged by this layer.

Limits are configurable via `LLM_INPUT_SECURITY_*` (see
`.env.example`); defaults: body 10 MiB, JSON 1 MiB, 50 query params,
depth 20, 1000 items per collection, 10000 total nodes.

Report: `python scripts/input_security_report.py` or
`GET /api/v1/input-security/summary` (read key).
`POST /api/v1/input-security/validate` (execute scope) validates a
payload structurally without echoing it.

Honest gap: this enforces limits on every request but does not by
itself prove each endpoint schema was individually reviewed.
