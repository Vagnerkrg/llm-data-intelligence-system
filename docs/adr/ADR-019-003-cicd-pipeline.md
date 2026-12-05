# ADR-019-003 - CI/CD Pipeline

## Status

Accepted

## Date

2026-12-05

---

# Context

Issue #153 shipped the provider-neutral infrastructure (container
image, Compose file, Kubernetes manifests, drift detection, IaC
validation gate), but nothing builds, tests or deploys it
automatically. The only CI in the repository is `ci-tests.yml`, a
single job that runs `pytest tests` on pushes to `main` and a
hard-coded list of old feature branches — it does not cover the V1.32
branches, it does not validate the IaC, it does not build the image
and it deploys nothing.

The V1.32 cloud track (GitHub issues #150–#164) needs a pipeline
that validates code, infrastructure, security, tests, performance
gates and artifacts before any deployment, and that promotes versions
between environments in a controlled way (issue #154). This is the
third capability of the milestone.

Two constraints shape the pipeline. First, the cloud provider has
not been chosen yet, so there is no persistent environment to deploy
to: the deploy jobs validate the deploy procedure against the
runner's Docker host and are torn down with the runner. Second, the
local dev VM has no Docker daemon, so the `docker build` step is
validated in CI only.

---

# Problem

- There is no build step: the image from #153 is never built by CI,
  so a broken Dockerfile is discovered by hand, not by the pipeline.
- There is no promotion model: nothing stops a different artifact
  from being deployed to staging than the one tested in development.
- There is no approval gate: a merge to `main` could reach
  production with no human in the loop.
- There is no post-deployment validation: a deploy that starts but
  serves errors or 50% slower responses looks successful.
- Deployments are not observable: no structured record of what was
  deployed, where, when and by whom.
- The existing CI workflow does not run on V1.32 branches.

---

# Decision

Add `.github/workflows/ci-cd.yml` with these stages:

```text
lint → test → security + IaC validation → build → smoke
  → deploy development → deploy testing → deploy staging
  → (manual approval) → deploy production
```

- **One artifact per commit.** The build job builds the image once
  and tags it with the commit SHA. Every deploy job reuses that tag
  (`scripts/deploy.py` refuses any other tag, including `:latest`).
- **Promotion is a chain, not a jump.** `src/deployment/promotion.py`
  records every promotion and refuses to promote an artifact that is
  not the current one in the previous stage
  (development → testing → staging → production). Rollback restores
  the previous promotion — never a rebuild.
- **Production needs two gates:** the GitHub `production`
  environment approval (configured in the repository settings) and
  the `--confirm-production` flag. Either one missing aborts the
  deploy.
- **Every deploy fails closed first.** `scripts/deploy.py` runs the
  #155 config gate (`python -m src.config.runtime --strict`) for the
  target environment, waits for GET /health and runs the
  post-deployment validation before reporting success.
- **Post-deployment validation compares before and after**
  (`src/deployment/post_deploy.py`): latency, error rate and
  throughput against relative thresholds, or absolute health
  thresholds when there is no baseline (first deployment).
- **Deployments are observable.** `src/deployment/notifications.py`
  emits one JSON event per deployment lifecycle step to the
  `llm.deployment` logger (deployment started/completed/failed,
  rollback started/completed, promotion recorded). No chat or email
  integration — that needs a provider and credentials.
- **Smoke tests run twice:** once against the built image in the
  build job (`scripts/smoke_test.py`, stdlib only: health, OpenAPI,
  auth gate, read-only scope, authenticated read) and once in CI as
  pytest (`tests/test_deployment/test_smoke.py`, TestClient).
- **Security scanning is advisory-first.** `pip-audit` runs and
  reports, but does not block the pipeline until the first baseline
  triage lands — the repository pins 300+ dependencies and a
  blocking scan on day one would fail on known transitive CVEs
  nobody has triaged yet. The IaC secrets gate
  (`scripts/validate_iac.py`) is blocking from day one.

---

# Consequences

- Every pull request to `main` or a `feature/v1.32-*` branch runs
  lint, the full test suite, the security scan, the IaC validation,
  the image build and the smoke tests before it can merge.
- A merge to `main` deploys the same artifact through development,
  testing and staging, and stops before production until a reviewer
  approves.
- A deploy that fails the config gate, the health wait or the
  post-deployment validation reports failure and emits a
  `deployment_failed` event; rollback is a promotion of the previous
  tag.
- The deploy jobs on GitHub-hosted runners are procedure validation,
  not persistent environments: the stack is torn down with the
  runner. A persistent environment needs a self-hosted runner or a
  provider target (issue #164).

---

# Out of scope (blocked, needs a decision from Vagner)

- Production deployment target (which cluster/account) — issue #164.
- Managed artifact registry (the image is built on the runner and
  not pushed anywhere yet) — issue #164.
- Chat/email deployment notifications — needs a provider and
  credentials.
- Blocking `pip-audit` — after the first baseline triage.
- Formatting enforcement (`black --check`) — the existing codebase
  is not black-formatted; reformatting 500+ files is out of scope
  for this pipeline. The lint job checks syntax only
  (`compileall`).

---

# Tests

`tests/test_deployment/test_cicd.py` (21 tests): workflow stages in
order, deploy chain `needs`, production environment + confirm flag,
one artifact tagged with the commit SHA; promotion chain, refusal of
a different artifact, refusal to skip a stage, rollback, JSON
round-trip; post-deploy validation (healthy pass, latency/error/
throughput regressions fail, no-baseline absolute mode); deployment
events (no secret in the payload, unknown event rejected).
`tests/test_deployment/test_smoke.py` (5 tests): health public, 503
without a configured key, 401 without a header, 403 for the
read-only key on execute, 404 for an authenticated read of an
unknown execution.

---

## Alternatives considered

- **One job per environment in a single workflow run vs. separate
  workflows:** rejected — a single workflow keeps the promotion
  chain and the artifact tag in one place; separate workflows would
  need to pass the tag and the promotion log around by hand.
- **Rebuilding the image per environment:** rejected — it breaks
  the "test what you ship" rule; the same tag is promoted instead.
- **Blocking `pip-audit` from day one:** rejected — see the
  advisory-first decision above; blocking comes after triage.
- **A separate post-deploy-validation job:** rejected — jobs run on
  different runners, so a later job would find no deployed instance
  to validate. Validation runs inside each deploy job instead.
