# Cloud & Deployment Architecture

Target flow: Developer → Source Repository → CI/CD → Build & Test →
Container Image → Container Registry → Deployment → Environment
(UI, API, Agent Runtime, Persistence, Storage, Observability) →
Monitoring/Logging/Tracing.

Environments: development → testing → staging → production. Staging and
production are strict (see `src/config/runtime.py`): real secrets only from a
secret store, DEBUG off, fail-closed gates.

Principles: application code independent of cloud infrastructure;
configuration externalized; secrets never in code or images; reproducible
containers/builds; reversible deployments; isolated environments;
observability and security from deployment; health checks independent of
business logic; explicit persistent vs temporary data; scaling must not
change cognitive logic; local development keeps working.

Each strategy is tracked as a declared decision in
`src/cloud_architecture/`; see ADR-019-029. The completeness gate is
fail-closed while any strategy lacks an accepted decision.
