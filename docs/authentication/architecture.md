# Authentication baseline (issue #92)

Flow: client -> credential presentation (reference only) -> injected
verifier -> Identity -> AuthenticationContext -> API -> application ->
agent runtime. Failure: generic 401 + audited authentication event.

- Initial mechanism: `api_key` (existing runtime check, #171); the
  verifier is substitutable for bearer token/session/OAuth2/mTLS later,
  preparing the future UI.
- Credentials are never stored in code, logs, events or this module;
  configuration is externalized and referenced, never valued here.
- Contexts expire (configurable TTL, capped by identity expiry);
  expired/disabled/missing/invalid all fail closed and generically.

## Runbook
- Report: `python scripts/authentication_report.py` (exit 0 only when
  the declared baseline is ready; 2 = insufficient data / not ready).
- A spike of `authentication_failure` events: check category mix
  (missing vs invalid vs expired) before rotating anything; never log
  or ask for the credential value.
- Rotating a credential: update the external reference target, then
  re-declare the method expiry policy if it changed.
