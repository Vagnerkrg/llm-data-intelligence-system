# CI/CD — Strategy (V1.32, issue #154)

> ADR: [ADR-019-003](../adr/ADR-019-003-cicd-pipeline.md)
> Workflow: [.github/workflows/ci-cd.yml](../../.github/workflows/ci-cd.yml)
> Status: pipeline shipped. The artifact registry is GHCR
> (`ghcr.io/vagnerkrg/llm-data-intelligence-system`, free for public
> repositories) — the build job pushes the smoke-verified image there
> and the deploy jobs pull that same tag, because GitHub-hosted
> runners are ephemeral and never share a local image. The production
> target (a persistent environment) is still blocked on the cloud
> provider choice (decision pending with the project owner).

## Pipeline

```text
lint → test → security + IaC validation → build → smoke
  → deploy development → deploy testing → deploy staging
  → (manual approval) → deploy production
```

| Stage | What it does |
| --- | --- |
| `lint` | Syntax check (`compileall`) on `src/`, `tests/`, `scripts/`. No formatting gate — the codebase is not black-formatted (see ADR). |
| `test` | Full suite: `pytest tests -q`. |
| `security` | IaC secrets gate (blocking) + `pip-audit` (advisory until the first baseline triage). |
| `iac-validate` | `python scripts/validate_iac.py` (structure, probes, resources, no literal secrets). |
| `build` | `docker build` once, tagged with the commit SHA; smoke-tests the built image (`scripts/smoke_test.py`); pushes the smoke-verified image to GHCR (`ghcr.io/vagnerkrg/llm-data-intelligence-system:<sha>`). |
| `smoke` | `tests/test_deployment/test_smoke.py` (TestClient, no server needed). |
| `deploy-*` | `scripts/deploy.py` per environment, with the promotion log passed between jobs as an artifact. Each deploy job logs in to GHCR, builds the Compose `.env` file with `scripts/ci_write_env.py` (placeholders from `.env.example`, secret values from the job env), and pulls the promoted image tag from GHCR. |

## Promotion model

**The same artifact is promoted between environments, never
rebuilt.** The image is built once per commit and tagged with the
commit SHA; `scripts/deploy.py` refuses any other tag.

```text
development → testing → staging → (approval) → production
```

`src/deployment/promotion.py` records every promotion
(`PromotionLog`, JSON) and refuses to promote an artifact that is
not the current one in the previous stage, or to skip a stage.
Rollback restores the previous promotion — never a rebuild.

## Deployment

`scripts/deploy.py --environment <env> --image <image>:<sha>`:

1. Validates the inputs (known environment, SHA tag, production
   requires `--confirm-production`).
2. Runs the fail-closed config gate for the target environment.
3. Records the promotion.
4. Deploys with `docker compose up -d` using the artifact tag.
5. Waits for GET /health (up to 300 s, `--health-timeout`), then
   runs the post-deployment validation.

Secrets come from GitHub Secrets (staging/production). The deploy
job writes them into the Compose `.env` file with
`scripts/ci_write_env.py` before running `deploy.py` — the
container entrypoint runs the strict config gate, so without the
real keys in `.env` a staging/production container would fail at
startup. The script overrides only the three secret keys
(`LLM_API_KEY`, `LLM_API_KEY_READONLY`, `GROQ_API_KEY`) and never
prints their values; every other line is copied verbatim from
`.env.example`, so a local `.env` is never clobbered. On
GitHub-hosted runners the deploy validates the procedure against
the runner's Docker host; the stack is torn down with the runner.
A persistent environment needs a self-hosted runner or a provider
target (issue #164).

## Post-deployment validation

`src/deployment/post_deploy.py` compares a metric snapshot taken
before the deployment with one taken after it:

- latency p95 may grow 25%, error rate 1 point, throughput may fall
  20% — beyond that the deployment is a regression;
- without a baseline (first deployment) only the absolute health
  thresholds apply (p95 ≤ 2000 ms, error rate ≤ 5%).

`scripts/post_deploy_validate.py` collects snapshots from a live
instance or reads them from JSON files. A failed validation fails
the deploy job and emits a `deployment_failed` event.

## Smoke tests

`scripts/smoke_test.py` (stdlib only, against a live URL) and
`tests/test_deployment/test_smoke.py` (TestClient) check the same
five things: health is up, the OpenAPI contract is served, the auth
gate rejects requests without a key (401 configured / 503
unconfigured), the read-only key cannot execute (403), and an
authenticated read of an unknown execution returns 404.

## Observability of deployments

Every deployment and rollback emits a structured JSON event to the
`llm.deployment` logger (`src/deployment/notifications.py`):
`deployment_started`, `deployment_completed`,
`deployment_failed`, `rollback_started`, `rollback_completed`,
`promotion_recorded`. A log shipper (issue #159) consumes them;
there is no chat/email integration yet.

## Rollback

- `kubectl rollout undo` (Kubernetes) or re-running `deploy.py`
  with the previous tag (Compose);
- the promotion log records the rollback as a new promotion with
  status `rolled-back`, so the history stays auditable.
