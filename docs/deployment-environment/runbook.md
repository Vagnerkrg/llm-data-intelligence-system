# Deployment environments — runbook (issue #125)

Declare each environment (target compose/kubernetes/provider_neutral, image,
components network/api/ui/persistence/storage/observability, env var names,
secret references) via `POST /api/v1/deployment-env/environments` or inspect
with `python scripts/deployment_env_report.py` (exit 0 only when every
declared environment is ready; 2 = blocked or insufficient data).

Strict environments (staging/production) require: image pinned by sha256
digest, TLS on public ingress, backup strategy, secret references and a
declared rollback image. Never declare secret values — references only.
Provisioning itself uses the existing Dockerfile/Compose/k8s IaC and is a
manual, deliberate operator step; this module provisions nothing.
