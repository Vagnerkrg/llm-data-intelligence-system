# Secrets & Configuration Security (issue #95)

## Layers
Application → `TypedConfigLoader` → `ConfigProvider`
(`EnvironmentProvider`, `MappingProvider` for local/tests, `ChainProvider`
to slot in a future secret provider without touching business logic).

## Categories
- **public**: application settings, feature flags, non-sensitive runtime.
- **private**: internal endpoints, operational configuration.
- **secret**: API keys, tokens, credentials, encryption/auth secrets.
  No defaults, placeholder/short values rejected, wrapped in
  `SecretValue`; `reveal()` is the only escape hatch, at the consumer.

## Rules
- Secrets never in code, repository, logs, traces, metrics or responses.
- Errors name fields, never values; `redact`/`redact_text`/
  `safe_exception_message` sanitize every output surface.
- `scan_for_leakage` guards commits/fixtures/mocks (rule + line only).
- `.env` stays unversioned; `.env.example` carries names/placeholders only.
- Tests use clearly fake values only; least privilege for credentials.
- Declared baseline gate is fail-closed: empty = "insufficient data";
  ready requires all categories, all capabilities, a declared provider,
  independent approval and a fresh declaration. Ready does not prove no
  secret exists anywhere in code, logs or history.

## API / CLI
`/api/v1/config-security/*` (read summary; execute declarations/scan).
`scripts/config_security_report.py` exits 0 only when the gate is ready.
