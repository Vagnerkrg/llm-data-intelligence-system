# Data Protection & Secure Logging (#96)

Flow: Application Data -> Classification -> Detection ->
Redaction/Masking -> Secure Logging/Trace -> Observability Storage.
API: Internal Data -> Response Sanitization -> Public API Response.

- `src/data_protection/core.py`: classify_field, redact_text,
  redact_payload, mask_value, sanitize_response, sanitize_error,
  SecureLoggingFormatter, format_trace/event/metrics.
- `platform.py`: declared baseline + fail-closed gate (surfaces:
  agent runtime, cognitive pipeline, memory, knowledge, learning,
  evolution, traces, events, metrics, errors, API, storage, fixtures).
- API `/api/v1/data-protection/{summary,declarations,protect}`;
  CLI `scripts/data_protection_report.py` (exit 2 unless ready).
- Env: `LLM_DATA_PROTECTION_*` (names/placeholders only).

Runbook: gate blocked -> read blockers, declare missing
classifications/surfaces/capabilities with independent approval;
never paste real secrets/prompts into declarations or logs.
