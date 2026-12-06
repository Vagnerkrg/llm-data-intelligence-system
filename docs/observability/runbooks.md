# Observability Runbooks — V1.32 (#159)

One runbook per alert rule (13) plus the release-regression
procedure. Every runbook follows the same shape: what it means,
how to confirm, what to do, when to escalate.

**Common first steps for every alert:**

1. Open `GET /api/v1/observability/alerts` — read the firing
   alert, its `last_value`, `started_at` and `correlation_id`.
2. Open the matching dashboard
   (`GET /api/v1/observability/dashboards/{key}`).
3. Check the SLO report
   (`GET /api/v1/observability/slos`) — is an error budget burning?
4. Acknowledge the alert
   (`POST /api/v1/observability/alerts/{rule_key}/acknowledge`)
   so the team knows someone owns it.

## 1. High error rate — `high_error_rate` (Critical)

**Means:** more than 5% of executions errored in the window.
**Owner:** platform team.

1. Confirm on the Application dashboard: `executions_failed`
   rising, and on the API dashboard: `errors_total` by endpoint.
2. Read the last error events in the JSONL logs for the
   `correlation_id` of the alert.
3. If one endpoint dominates, check its recent deploy marker
   (`ReleaseMarker`) — a bad deploy is the most common cause.
4. If the error is a provider failure (Hugging Face 429/5xx),
   the fallback embeddings path should engage; verify the logs
   show the fallback, not a crash.
5. **Escalate** if the error rate stays above 5% for 15 minutes
   or the error budget is exhausted: consider rolling back the
   last deploy (see "Release regression").

## 2. High latency — `high_latency` (Warning)

**Means:** p95 execution latency above 2.000 ms.
**Owner:** platform team.

1. Confirm on the API dashboard (`execution_duration_ms`) and the
   Cognitive dashboard (reasoning / planning duration).
2. Check the Infrastructure dashboard: CPU, memory and disk.
   Saturation points at the platform, not the model.
3. Check the Database and Queue dashboards: a slow dependency
   shows up as latency here first.
4. If the model download is cold (first run after a restart),
   latency is expected once — verify it recovers.
5. **Escalate** to Critical if p95 stays above 2.000 ms for 30
   minutes or the latency SLO breaches.

## 3. Service down — `service_down` (Critical)

**Means:** the API does not answer `/ready`.
**Owner:** platform team.

1. Check the container: `docker compose ps` — is the `api`
   service running?
2. Read the container logs for the last exception before the
   outage.
3. Restart the service: `docker compose restart api`.
4. If it crashes on start, check the fail-closed config gate
   (`python -m src.config.runtime --strict`) — a missing secret
   or placeholder blocks startup by design.
5. **Escalate** if the service does not stay up after a restart.

## 4. Dependency failure — `dependency_failure` (Critical)

**Means:** at least one registered dependency is down.
**Owner:** platform team.

1. Read `GET /ready` — the `dependencies` map names the failing
   dependency.
2. Follow the specific runbook for that dependency (5–8 below).
3. If several dependencies fail together, suspect the host or
   the Docker network, not the dependencies.

## 5. Database failure — `database_failure` (Critical)

**Means:** the database dependency is down.
**Owner:** platform team.

1. Check the Database dashboard (`database_up`,
   `database_errors_total`).
2. Check the Postgres container: `docker compose ps db`, then
   its logs.
3. Verify the connection settings in the runtime config
   (`LLM_DATABASE_URL` / Postgres variables) — no hardcoded
   credentials; the fail-closed gate rejects placeholders.
4. Restart the database container if it is down; verify the
   data volume is intact before any destructive action.
5. **Escalate** if data looks lost: restore from the latest
   backup (`backup_file` / `import_traces`) — never delete a
   volume to "fix" it.

## 6. Queue failure — `queue_failure` (Critical)

**Means:** the queue dependency is down.
**Owner:** platform team.

1. Check the Queue dashboard (`queue_depth`,
   `queue_failures_total`).
2. Check the Redis/queue container and its logs.
3. A growing `queue_depth` with a healthy queue means the
   consumer is stuck — check the consumer logs, not the queue.
4. Restart the queue container only after confirming the depth
   is not a consumer problem.

## 7. Cache failure — `cache_failure` (Critical)

**Means:** the cache dependency is down.
**Owner:** platform team.

1. Check the Cache dashboard (`cache_hit_rate`,
   `cache_evictions_total`).
2. The platform degrades gracefully without cache (slower, not
   down) — confirm executions still succeed, only slower.
3. Restart the cache container; a cold cache is expected and
   warms up on its own.

## 8. Provider failure — `provider_failure` (Critical)

**Means:** the model provider (Hugging Face) is unreachable.
**Owner:** platform team.

1. Confirm: the logs show HF download/connection errors.
2. Verify the fallback embeddings path engaged (hash fallback,
   384 dims) — executions should continue with lower semantic
   quality, not fail.
3. If executions fail instead of falling back, that is a bug in
   the fallback factory — treat as a regression, not an outage.
4. No action on the provider itself: wait for recovery and
   verify the real model resumes when the cache is warm.

## 9. High CPU — `high_cpu` (Warning)

**Means:** CPU usage above 85%.
**Owner:** platform team.

1. Confirm on the Infrastructure dashboard and check whether
   the spike matches a burst of executions or a stuck process.
2. If one execution is spinning, identify it by `execution_id`
   in the traces and cancel it.
3. **Escalate** if CPU stays above 85% for 15 minutes: the
   platform needs capacity work (issue #150) or autoscaling
   (issue #160) — not a restart loop.

## 10. High memory — `high_memory` (Warning)

**Means:** memory usage above 85%.
**Owner:** platform team.

1. Confirm on the Infrastructure dashboard.
2. A common cause is the embedding model loaded twice (HF model
   + fallback) — check the logs for duplicate loads.
3. Restart the API container as a short-term relief only;
   **escalate** if memory climbs again within the hour — that is
   a leak, and restarting hides it.

## 11. Storage exhaustion — `storage_exhaustion` (Warning)

**Means:** disk usage above 90%.
**Owner:** platform team.

1. Confirm on the Infrastructure dashboard.
2. Usual suspects: JSONL logs and the SQLite trace store in
   `data/observability`.
3. Run retention enforcement (`RetentionEnforcer`) — it deletes
   finished traces past retention and prunes old log lines.
4. Export a backup (`export_traces`) before deleting anything
   by hand.
5. **Escalate** if usage returns above 90% within a day: the
   retention windows need review, not another manual cleanup.

## 12. Certificate expiration — `certificate_expiration` (Warning)

**Means:** a TLS certificate expires in less than 14 days.
**Owner:** platform team.

1. Identify the certificate from the alert labels.
2. Renew it through the normal issuance flow; verify the new
   expiry with `GET /ready` after the renewal.
3. **Escalate** if expiry is under 48 hours — treat as Critical
   until renewed.

## 13. Security alert — `security_alert` (Critical)

**Means:** more than 10 denied authentication events in the
window.
**Owner:** security / platform team.

1. Read the audit log (`llm.security_audit` and
   `llm.observability_audit`) for the denied attempts: source,
   key identity, endpoint.
2. If the attempts come from one source, block it at the edge
   and rotate any key that looks compromised.
3. If the attempts are our own service (wrong key in config),
   fix the config — do not silence the alert.
4. **Escalate immediately** if any attempt succeeded after
   denials: rotate keys, review the audit trail, and treat it
   as an incident.

## Release regression

**Means:** the after-deploy window is worse than the
before-deploy window (error rate +0.02 or p95 latency +25%).

1. Confirm the regression report: which metric regressed and by
   how much.
2. Check the correlated alerts — a regression usually fires
   `high_error_rate` or `high_latency` as well.
3. **Roll back** to the previous artifact tag
   (`scripts/deploy.py` rollback / promotion chain from #154).
4. Verify the after-rollback window returns to baseline before
   closing the incident.
5. File the regression against the deploy; do not re-deploy the
   same artifact without a fix.
