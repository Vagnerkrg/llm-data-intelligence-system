# ADR-019-033 — CI/CD gate inventory and validation (issue #123)

Status: proposed (staging; integration pending)

## Context

The CI/CD pipeline already exists: `.github/workflows/ci-cd.yml`
(issue #154, ADR-019-003) plus the older `ci-tests.yml`. Issue #123
asks for the full pipeline contract (validation, testing, security,
build, package, publish, deploy, verify). Rewriting the workflow is
out of scope here — the app lacks the Workflows permission and the
merge queue (#190 first) owns pipeline changes.

## Decision

Add `src/cicd_gates/`: a declared-gate catalog mirroring the issue
stages, a static inventory parser for workflow text (jobs, needs,
environments, actions, secret names only), and fail-closed
validation. A gate counts only when declared `blocking`; advisory
gates block the verdict unless config explicitly allows them. Deploy
jobs must depend transitively on test and build jobs; a production
environment requires a declared approval; literal secrets, write-all
permissions and `pull_request_target` block. No declaration means
"insufficient data" — never an invented pass.

## Consequences

- Gaps become explicit findings instead of silent assumptions.
- Stdlib only, provider-neutral, cost 0.0; nothing executes CI,
  edits workflows, or deploys.
- API `/api/v1/cicd-gates/*` (read on GET, execute on POST) and CLI
  `scripts/cicd_gates_report.py` (exit 0 only when ready).
