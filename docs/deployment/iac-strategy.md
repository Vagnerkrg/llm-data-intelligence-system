# Infrastructure as Code — Strategy (V1.32, issue #153)

> ADR: [ADR-019-002](../adr/ADR-019-002-infrastructure-as-code.md)
> Status: provider-neutral foundation shipped. Provider-specific
> Terraform, managed services and costs are blocked on the cloud
> provider choice (decision pending with the project owner).

## What exists

| Artifact | Purpose |
| --- | --- |
| `Dockerfile` | Multi-stage image (builder + runtime), non-root, HEALTHCHECK on `/health`. Serves the secured app (`src.api.app:app`). |
| `docker/entrypoint.sh` | Fail-closed startup gate (`python -m src.config.runtime --strict`) then uvicorn. |
| `docker-compose.yml` | Local deployment: `api` service plus a `redis` service (local-only, AOF persistence), secrets from `.env`, HF cache volume. (#158) |
| `k8s/namespace.yaml` | `llm-data-intelligence` namespace. |
| `k8s/configmap.yaml` | Non-secret config (environment, feature flags, rate limit, cache/queue backends). (#158) |
| `k8s/secret.yaml` | Secret **template** — `REPLACE_ME` placeholders only. |
| `k8s/deployment.yaml` | 1 replica, probes on `/health`, resources, non-root security context. |
| `k8s/redis-deployment.yaml` | Redis 1 replica, `redis-cli ping` probes, AOF volume, non-root uid 999. (#158) |
| `k8s/redis-service.yaml` | ClusterIP service (internal only). (#158) |
| `k8s/redis-pvc.yaml` | 1Gi persistent volume claim for the AOF. (#158) |
| `k8s/service.yaml` | ClusterIP service (internal only). |
| `src/deployment/drift.py` | Declared-vs-observed drift detection + report. |
| `scripts/validate_iac.py` | Structure + secrets gate, run locally and in CI. |

## Environment model

Four profiles, defined by `src/config/runtime.py` (issue #155):

| Profile | Startup gate | Notes |
| --- | --- | --- |
| `development` | warns only | Local work; `--strict` still enforced by the container entrypoint. |
| `testing` | warns only | CI and test runs. |
| `staging` | fails closed | Real `LLM_API_KEY` required, debug off, audit logging on. |
| `production` | fails closed | Staging rules + real `GROQ_API_KEY` required. |

The same container image runs in every environment; only the
environment variables change. The image tag is the commit SHA in CI
(issue #154) — never `:latest` in staging/production.

## Lifecycle

```text
Define → Code → Validate → Plan → Review → Approve → Apply
  → Validate → Monitor → Detect drift → Remediate → Retire
```

- **Validate:** `python scripts/validate_iac.py` — structure, probes,
  resources, security context, and no real secret in any IaC file.
  Runs locally and in CI before any build.
- **Plan / Review / Approve:** every change is a pull request; the
  production deploy job in CI requires a GitHub environment approval
  (issue #154).
- **Apply:** `docker compose up` locally;
  `kubectl apply -f k8s/` on a cluster.
- **Monitor / Detect drift:** `src/deployment/drift.py` compares the
  declared state (from `k8s/deployment.yaml`) with the observed state
  (from the process environment) and reports mismatches with
  severities — critical for a different image or environment profile,
  warning for replicas, resources, rate limit and feature flags.
- **Remediate:** re-apply the manifests; the Deployment is the source
  of truth and the cluster converges to it.
- **Retire / Destroy:** `docker compose down` locally;
  `kubectl delete -f k8s/` on a cluster. Destroy is always an explicit
  human action, never a CI step.

## Rollback

- **Configuration rollback:** re-apply the previous ConfigMap/Secret
  and restart the Deployment (`kubectl rollout restart`).
- **Infrastructure rollback:** `kubectl rollout undo deployment/
  llm-data-intelligence-api` returns to the previous ReplicaSet.
- **Image rollback:** redeploy the previous image tag (the commit
  SHA). Tags are immutable in CI, so the previous artifact always
  exists.

## Secrets

Secrets are never committed and never baked into the image:

- local: `.env` (gitignored, see `.env.example`);
- cluster: replace the `REPLACE_ME` placeholders in `k8s/secret.yaml`
  at deploy time, or — preferably — use the cluster secret manager
  (issue #156);
- the container entrypoint refuses to start staging/production
  without a real `LLM_API_KEY`, so a forgotten placeholder fails
  loudly instead of serving 503s.

## What is NOT here yet (blocked on the provider decision)

Terraform per provider, managed VPC/load balancer/ingress, managed
database, managed queue/cache, multi-region DR, real FinOps cost
tables and the production deployment target. Each is tracked by its
own V1.32 issue (#152, #156–#158, #160–#162, #164).
