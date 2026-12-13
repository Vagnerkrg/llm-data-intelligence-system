# ADR-019-014 — Database & persistent data services (local model)

Status: accepted (V1.32 #157)

## Decision
Model the persistence layer provider-neutrally in `src/database`:
catalog of data domains (transactional, execution state, cognitive
memory, knowledge, observability, artifacts, cache) mapped to
relational/object/vector/cache services; migration plans that are
versioned with rollback, validation and approval; governance with
owner/classification/retention/auditable deletion; health, growth
and cost only from declared samples.

Locally, Postgres and Redis run as containers (cost 0.0). No managed
cloud service is provisioned by this code and no credentials are
stored in it. Cache is never a primary source; data services must
be private with encryption at rest and in transit declared.

## Consequences
- Applying a migration stays a human-approved operation outside the
  model; plans require rollback before approval.
- Undeclared metrics surface as "insufficient data", never invented.
- Backup/restore execution remains with #152 (src/dr); this layer
  reports declared backup age and RPO/RTO only.
