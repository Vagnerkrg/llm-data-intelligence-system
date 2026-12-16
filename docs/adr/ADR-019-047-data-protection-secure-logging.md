# ADR-019-047 — Data Protection & Secure Logging (#96)

Status: accepted (declared baseline, fail-closed).

## Decision
Classification (public/internal/confidential/secret) drives protection:
secrets, credentials, tokens, API keys and auth data are always
redacted; confidential content (prompts, responses, personal/business
data) is minimized to length + hash unless policy explicitly allows;
metrics carry numbers only. Secure logging/trace/error formatters
never echo sensitive values. Prompt/response logging is off by
default. Declarations carry metadata only; empty = insufficient data;
independent approval and fresh declaration required for `ready`.

## Honest limits
Baseline declared only: existing runtime log/trace paths are not yet
religated through these formatters, so `ready` does not prove no leak
at runtime. Retention/disposal enforcement in observability storage
and fixture audit remain open. Issue stays open (Refs) until proof.
