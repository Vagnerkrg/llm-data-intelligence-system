# ADR-019-046 — Secrets & Configuration Security

Issue #95. Configuration is typed and split into public / private / secret.
Secrets load through a substitutable provider (environment today, secret
provider later), are wrapped in `SecretValue` (never rendered), have no
defaults, reject placeholders, and fail fast by field name only. Redaction
covers logs, traces, metrics labels, exceptions and API responses; a
leakage scanner supports commit/fixture protection and returns rule+line
only. Provider-neutral, stdlib only, local cost 0.0. Distinct from #155
(runtime wiring), #121 (reference lifecycle) and #144 (env parity).
