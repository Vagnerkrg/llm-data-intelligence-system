# ADR-019-015 — V1.32 final integration & release gate (#164)

## Context
The V1.32 modules land at different times (main, open PRs, local
staging). Declaring the release ready from intentions would be
dishonest; the issue requires READY only with validated evidence.

## Decision
- `src/release/` holds a declared module catalog (where each
  capability lives), an evidence checklist per module
  (implemented, tests_passing, ci_green, merged, docs_updated),
  blockers, and an honest gate: READY only when every critical
  module passes every item with fresh evidence, coverage meets the
  declared minimum, and no critical blocker is open. Otherwise
  NOT READY, with reason "insufficient data" when coverage is low.
- Rollout/rollback is a declared plan document with human
  approval; thresholds without declaration are "insufficient
  data". Nothing deploys, tags or publishes from this module.
- Release notes are generated from declared states and recorded
  evidence only.
- Stdlib only, provider-neutral, local cost 0.0.

## Consequences
- The gate stays NOT READY until the merge queue lands and
  evidence is recorded per module — by design.
- Tagging v1.32.0 and publishing a GitHub Release remain manual,
  human-approved steps after the gate turns READY.
