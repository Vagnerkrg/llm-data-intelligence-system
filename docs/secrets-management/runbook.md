# Secrets management runbook (#121)

## What this is
An inventory of secret **references** with owners, purposes, declared
rotation schedules and expiry dates. Values never enter this system.

## Declare a reference
`POST /api/v1/secrets/references` (execute scope) with name
(UPPER_SNAKE_CASE), environment, opaque reference, source kind
(`secret_store`/`ci_secret`/`env_file`/`mounted_file`), owner, purpose,
criticality, consumers and declared dates/interval.

## Declare what must exist
`POST /api/v1/secrets/expected` per environment; missing expected
references block the dashboard verdict.

## Check health
`GET /api/v1/secrets/dashboard`, `GET /api/v1/secrets/alerts`, or
`python scripts/secrets_report.py --kind summary|inventory|rotation|expiry`
(exit 0 only when healthy, 2 otherwise).

## Rotate (planned, human-executed)
`POST /api/v1/secrets/rotation-plan` returns a checklist. Execute it in
the provider: create new version, deploy reference, verify health,
revoke old version, update the inventory. Strict environments require
human approval. A reference declared `compromised` means revoke first,
then reissue, as an incident.

## Rules
- Never paste a secret value into any payload, log or ticket.
- One reference per environment; sharing breaks isolation.
- Staging/production should use a secret store or CI secret, not
  `env_file`.
- No declared schedule = "insufficient data": declare dates instead of
  guessing.
