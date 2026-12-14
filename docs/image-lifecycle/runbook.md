# Image lifecycle runbook (issue #124)

## Naming and tags
- Repository: lowercase `name` or `team/name`.
- Release tag: semver (`1.32.0`), never overwritten.
- Commit tag: `sha-<short-or-full-commit>`, must match `commit_sha`.
- Mutable tags (`latest`, `dev`, `staging`, `main`, ...) are for
  development only and are blocked in production.
- Production references are pinned by digest:
  `llm-data-intelligence-system:1.32.0@sha256:<64 hex>`.

## Publish / promotion gate
A declared image is publishable only with: valid repository/tag,
traceable commit SHA, a fresh declared vulnerability scan within
the configured critical/high ceilings, no declared secrets in the
image, and — for production — digest pin plus declared provenance
(builder + source ref). Promotion keeps the same digest across
development → staging → production; staging/production promotion
without a digest is blocked. Decisions are recommendations: the CI
performs any real push, with its own credentials, outside this code.

## Retention and cleanup
Retention windows per environment and a minimum keep count are
configurable (`LLM_IMAGE_*`). The planner only lists keep /
delete-candidate / review; production, release and the most recent
images are protected, unknown age goes to review, and deletion
always needs human approval. Nothing here deletes anything.

## Rollback
Rollback candidates are production images explicitly declared
healthy, newest first, identified by digest. No declared healthy
image means `insufficient data` — health is never assumed.

## Troubleshooting
- `scan_not_declared` / `*_count_unknown`: declare the scanner
  result; absence is treated as unknown, not clean.
- `mutable_tag_in_production`: promote the digest-pinned release.
- `digest_required_in_production`: record the image digest from CI.
- CLI: `python scripts/image_lifecycle_report.py [dashboard|retention|images]`
  exits 2 unless every declared image is publishable.
