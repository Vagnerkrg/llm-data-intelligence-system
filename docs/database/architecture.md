# Database & persistent data services

## Architecture
Application → persistence abstraction → relational (transactional,
execution state, memory, observability), object storage (artifacts,
backups, reports), vector storage (knowledge, embeddings), cache
(never a primary source). Locally: Postgres + Redis containers,
filesystem object storage, ChromaDB vectors — provider-neutral, no
paid managed service.

## Migrations
Expand → backfill → validate → contract for minimal downtime.
Every migration is versioned, declares rollback and validation
checks, and destructive/production plans require approval. The
model plans only; it never executes DDL.

## Governance & lifecycle
Create → active → access → modify → archive → expire → delete →
audit. Each domain declares owner, classification and retention;
deletion must be auditable (JSONL audit store).

## Health, growth, cost
Declared samples only: storage/connection saturation, backup age,
replication lag, monthly cost vs declared budget. Without samples
the dashboard says "insufficient data". Local cost is 0.0.

## Troubleshooting
- "insufficient data": declare samples/budget/RPO/RTO via LLM_DB_*.
- Catalog invalid: a service is public, unencrypted, or cache was
  marked as a primary source.
- Migration invalid: missing version, rollback or validation.
