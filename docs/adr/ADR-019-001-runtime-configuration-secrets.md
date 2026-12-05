# ADR-019-001 - Runtime Configuration & Secrets Management

## Status

Accepted

## Date

2026-12-05

---

# Context

V1.30 closed with the API protected (API key auth, scopes, rate
limiting, audit logging), but the process still reads its configuration
ad hoc: `src/config/settings.py` holds five fields with no validation,
`src/api/rate_limit.py` parses its limit inline, and nothing checks
that a deployment is actually configured before it starts serving
traffic. A production process started without `LLM_API_KEY` does not
fail — it serves 503 on every request (V1.30 fail-closed auth), which
is safe but silent. A process started with `DEBUG=true` in production
exposes tracebacks and the interactive docs. A read-only key equal to
the full key silently grants full scope (ADR-018-003).

The V1.32 cloud track (GitHub issues #150–#164) needs a configuration
layer it can trust: containers, CI/CD, cache/queue, database and
autoscaling all consume the same environment variables. This is the
first capability of the milestone (GitHub issue #155), and it is the
dependency every other V1.32 issue builds on.

---

# Problem

- There is no single place that defines which environment variables
  the process needs, which are required per environment, or what a
  valid value looks like.
- There is no startup gate: an insecure configuration is discovered
  by the first failing request, not by the deployment.
- Secrets have no redaction contract outside API error responses:
  any new log line or report can leak a key by accident.
- Feature flags (rate limiting, audit logging) do not exist, so an
  operator cannot disable a control deliberately — or rather, cannot
  do it in a visible, validated way.

---

# Decision

Add `src/config/runtime.py`: a validated runtime-configuration layer,
additive to the existing `Settings` (which is untouched).

```text
environment ──► load_runtime_config() ──► RuntimeConfig ──► validate / ensure
secrets ──────► (env vars only)          (frozen dataclass)     │
feature flags ─► (LLM_FEATURE_FLAGS)                            ▼
                                                        fail-closed gate
                                                 python -m src.config.runtime
```

1. **Profiles:** `development`, `testing`, `staging`, `production`.
   `staging` and `production` are strict: debug must be off, a real
   `LLM_API_KEY` is required, audit logging cannot be disabled.
   Production additionally requires a real `GROQ_API_KEY`.
2. **Fail-closed gate:** `validate_runtime_config()` lists every
   violation; `ensure_runtime_config()` raises `RuntimeError` with
   the full list. The deployment entrypoint runs
   `python -m src.config.runtime [--strict]` before starting the
   server. Without `--strict`, development/testing only warn, so
   local work is never blocked by the gate.
3. **Placeholders are missing:** values shipped in `.env.example`
   (`your_api_key_here`, `change_me`, …) count as "not configured".
4. **Cross-field rule:** the read-only key must differ from the full
   key (ADR-018-003).
5. **Secrets never leave in clear text:** `redact_mapping()` and
   `config_report()` mask every value whose key looks sensitive
   (same key set already redacted from API error responses).
   The startup report only states facts ("key is set"), never values.
6. **Feature flags:** `LLM_FEATURE_FLAGS` (`flag=true,other=false`).
   Known flags today: `rate_limiting`, `audit_logging` — both default
   to enabled and are wired into `check_rate_limit` and
   `log_security_event`. Unknown flag names are ignored so a typo can
   never silently disable a control.
7. **Lenient parsing, strict validation:** invalid scalars fall back
   to safe defaults at load time (the behaviour the V1.30 limiter
   already uses); hard requirements are enforced by validation,
   not by parsing.

---

# Consequences

- Deployments fail fast with a readable list of violations instead
  of serving errors.
- Every V1.32 issue can rely on `load_runtime_config()` instead of
  reading `os.environ` inline.
- Disabling audit logging in staging/production is now a
  configuration error, not a silent governance hole.
- The flags are deliberately few: a new flag is only added when a
  feature needs runtime toggling.

# Out of scope (blocked, needs a decision from Vagner)

- A cloud secrets manager (AWS Secrets Manager, GCP Secret Manager,
  Azure Key Vault): choosing one requires the cloud provider
  decision. Until then, secrets come from environment variables
  injected by the deployment (Docker Compose `env_file`, Kubernetes
  `Secret`), never from the repository.
- Database credentials, encryption keys and signing keys: no such
  values exist in the codebase yet; they join this module when the
  persistence (#157) and encryption work lands.
- Terraform / provider-specific IaC: covered by #153 with
  provider-neutral manifests; provider Terraform waits for the
  provider decision.

---

# Tests

`tests/test_config/test_runtime_config.py` — 31 tests: loading and
defaults, every validation rule per profile, fail-closed gate,
redaction (values never appear in reports), both feature flags wired
(limiter no-ops when disabled, 429s when enabled; audit events
suppressed when disabled, emitted when enabled), and the startup-gate
CLI exit codes (0 valid, 1 strict/production violations, 0 warning
in development).

Full suite after this change: **1,372 collected, 1,372 passing**
(+31 new tests, zero failures). The 6 Hugging Face download
failures from the V1.29 baseline did not reproduce in this run —
the embedding model was already cached locally from the previous
runs, so the rate limit no longer blocks the suite on this machine.
```

## Alternatives considered

- **Extend `Settings` in place:** rejected — `Settings` is
  instantiated at import time by `src/main.py` and `src/api/health.py`,
  so adding required fields or raising at import would break the
  test suite and any import of the package. The new module is
  explicit and lazy.
- **Pydantic validation with `Field` constraints:** rejected for the
  same import-time reason and because the cross-field rules
  (read-only vs full key, per-environment requirements) read better
  as a plain `validate_*` function returning a list.
- **Fail on any violation in every environment:** rejected — local
  development without keys is the normal case (the V1.30 auth
  already fails closed per request). The gate is strict exactly
  where it matters: staging, production, and `--strict` (CI).
