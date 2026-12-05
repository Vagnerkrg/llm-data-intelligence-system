# ADR-019-002 - Infrastructure as Code (provider-neutral)

## Status

Accepted

## Date

2026-12-05

---

# Context

V1.30 closed with the API protected (API key auth, scopes, rate
limiting, audit logging) and V1.32 #155 gave the project a validated
runtime configuration layer: environment profiles, a fail-closed
startup gate (`python -m src.config.runtime --strict`) and a redaction
contract for secrets. What the project still lacks is a reproducible
way to run that secured process anywhere else: there is no Dockerfile,
no Compose file and no Kubernetes manifest in the repository, and the
only way to start the API today is `pytest` or a manual uvicorn
command on a developer machine.

The V1.32 cloud track (GitHub issues #150–#164) needs infrastructure
as code before anything else: containers are the unit that CI builds,
that staging runs and that any cloud provider deploys. This is the
second capability of the milestone (GitHub issue #153), and it is the
dependency CI/CD (#154), observability (#159), cache/queue (#158) and
autoscaling (#160) build on.

A constraint shapes every decision here: the cloud provider has not
been chosen yet (AWS, GCP or Azure — a decision pending with the
project owner). Anything provider-specific — Terraform modules per
provider, managed VPC/load balancer, managed database, managed
queue/cache, multi-region disaster recovery, real cost tables — is
out of scope for this issue and is recorded as blocked below. What
ships now is the provider-neutral foundation: a container image, a
Compose file and Kubernetes manifests that run on any provider, plus
the validation and drift detection that make them trustworthy.

---

# Problem

- There is no container image: the API cannot be built, shipped or
  run as an immutable artifact, so every environment is assembled by
  hand and drifts from the others.
- There is no health endpoint in the secured app: `src/api/health.py`
  exists but was never included in `src/api/app.py` (dead code found
  by the V1.29 audit), so no container runtime or Kubernetes probe
  has anything to check.
- There is no drift detection: nothing compares what the
  infrastructure declares with what is actually running, so a wrong
  image, a wrong environment profile or a silently changed flag is
  discovered by users, not by the platform.
- There is no validation gate for infrastructure changes: a
  Dockerfile without a healthcheck or a manifest with a real secret
  would only fail at deploy time — or worse, silently succeed.

---

# Decision

Ship provider-neutral infrastructure as code, validated in CI:

```text
Dockerfile (multi-stage, non-root, HEALTHCHECK)
  └─► docker/entrypoint.sh ──► python -m src.config.runtime --strict
                                └─► uvicorn src.api.app:app
docker-compose.yml (api service, env from .env, HF cache volume)
k8s/ (namespace, configmap, secret template, deployment, service)
src/deployment/drift.py (declared vs. observed state)
scripts/validate_iac.py (structure + secrets gate, used by CI)
```

- **The image runs the secured app.** The entrypoint serves
  `src.api.app:app` — the FastAPI app with V1.30 auth, scopes, rate
  limiting, security headers and audit logging — never the legacy
  `src/main.py` app, which has none of those controls.
- **The container fails closed.** The entrypoint runs the #155
  startup gate (`python -m src.config.runtime --strict`) before
  uvicorn starts, so a misconfigured staging/production container
  exits instead of serving 503s.
- **The image runs as non-root** (uid 10001) and the Kubernetes
  Deployment enforces `runAsNonRoot`, drops all Linux capabilities
  and sets resource requests/limits.
- **GET /health is wired into the secured app.** The health router
  from `src/api/health.py` is included in `src/api/app.py`. It
  returns status/app/version/environment only — no secret, no request
  data — and stays unauthenticated by design, like every health
  endpoint. The Docker HEALTHCHECK and the Kubernetes
  liveness/readiness probes use it.
- **Secrets never live in the IaC.** The Compose file reads `.env`
  (gitignored); the Kubernetes Secret holds `REPLACE_ME` placeholders
  only; `scripts/validate_iac.py` fails the build if a real secret
  value appears in any IaC file.
- **Drift is data, not a provider API.** `src/deployment/drift.py`
  compares a declared state (from `k8s/deployment.yaml`) with an
  observed state (from the process environment) and returns a report
  with severities. Fields the process cannot observe (image tag,
  replicas) are `None` and are skipped, never assumed to match.
- **The image tag is a placeholder on purpose.** The manifests ship
  `llm-data-intelligence-system:latest` so they apply anywhere; CI
  (#154) replaces the tag with the commit SHA at build time, and the
  same artifact is promoted between environments.

---

# Consequences

- The API can be built (`docker build`), run locally
  (`docker compose up`) and applied to any cluster
  (`kubectl apply -f k8s/`) with no provider account.
- Every infrastructure change goes through the same review path as
  code: a pull request, the `validate_iac.py` gate in CI and the
  drift report.
- The image is large (the project pins ML dependencies such as
  torch and sentence-transformers). A slim inference-only variant is
  future work; it does not block local or staging deployments.
- The Hugging Face model cache is a named Compose volume, so
  embedding-model downloads survive restarts instead of hitting the
  network (and the Hugging Face rate limit) on every start.

---

# Out of scope (blocked, needs a decision from Vagner)

- Terraform modules per provider (AWS/GCP/Azure) — blocked on the
  provider choice.
- Managed networking (VPC, load balancer, ingress) — issue #156.
- Managed database — issue #157.
- Managed queue/cache services — issue #158 (the provider-neutral
  abstraction ships there; only the managed backend is blocked).
- Multi-region disaster recovery — issues #152/#161.
- Real cost tables for FinOps — issue #162.
- Production deployment target (which cluster/account) — issue #164.

---

# Tests

`tests/test_deployment/test_iac.py` (22 tests): multi-stage
Dockerfile, non-root user, HEALTHCHECK on `/health`, entrypoint gate
order, no literal secrets in Dockerfile/Compose/Secret; Compose
healthcheck and env_file; every K8s manifest parses; Deployment
probes, resources and `runAsNonRoot`; Service selector matches
Deployment labels; drift detection (no drift, critical image/env
mismatch, warning replicas/flags, unknown fields skipped, JSON
report); `validate_iac.py` passes on the repo and fails on a
tampered copy; GET /health returns 200 without an API key.

---

## Alternatives considered

- **Terraform first:** rejected for now — Terraform without a chosen
  provider is either a stub or a guess at one provider's modules.
  The provider-neutral layer ships first; the Terraform modules land
  on top once the provider is chosen.
- **Healthcheck against `/docs` or `/openapi.json`:** rejected —
  those endpoints exist for humans and clients, not for probes, and
  probing them would couple liveness to the OpenAPI schema. Wiring
  in the existing (dead) health router was the smaller, honest fix.
- **Baking the model weights into the image:** rejected — the
  weights are large, versioned separately and downloaded on demand
  into the HF cache volume; baking them would make every rebuild
  download hundreds of megabytes for no benefit.
