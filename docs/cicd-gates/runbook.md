# CI/CD gates — inventory of the declared pipeline (issue #123)

The workflow itself is owned by issue #154 / the merge queue and is
**not** edited here. This document inventories what the main branch
(`7fad573f`) actually declares, so gaps are explicit.

## What exists on main

`.github/workflows/ci-cd.yml` — triggers: push and pull_request on
`main` and `feature/v1.32-*`; permissions `contents: read`.

| Job | Needs | Gate character |
|---|---|---|
| lint (compileall) | — | blocking (syntax only, no formatter) |
| test (pytest) | lint | blocking |
| security | lint | IaC secrets gate blocking; pip-audit advisory |
| iac-validate | lint | blocking |
| build (docker build + image smoke) | test, security, iac-validate | blocking; tag = commit SHA |
| smoke (TestClient) | build | blocking |
| deploy-development | smoke | environment `development` |
| deploy-testing | deploy-development | environment `testing` |
| deploy-staging | deploy-testing | environment `staging`, secrets via GitHub Secrets |
| deploy-production | deploy-staging | environment `production` (required reviewer) + `--confirm-production` |

Promotion log artifacts flow development → testing → staging →
production. `.github/workflows/ci-tests.yml` duplicates the test job
for older feature branches.

## Honest gaps against issue #123

- No dependency caching, formatter check, or type check.
- No coverage report, test report artifact, or failure notification.
- No secret scanning or container image scanning; dependency audit
  (pip-audit) is advisory, not blocking.
- No registry publish on main (image is built and smoked in-job;
  GHCR work lives in PR #190, not yet merged).
- No `timeout-minutes` or `concurrency` guard declared.
- Rollback is a deploy-script concern, not a declared pipeline gate.

These surface as findings when the declared spec is validated with
`scripts/cicd_gates_report.py spec.json .github/workflows/ci-cd.yml`
(exit 0 only when every required gate is declared blocking and the
workflow inventory passes). Closing a gap means changing the
workflow through the normal queue — never from this package.
