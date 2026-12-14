# ADR-019-034 — Container registry & image lifecycle as declared policy

Status: proposed (staging, issue #124)

## Context
Issue #124 asks for registry strategy, immutable tagging, promotion,
retention/cleanup, vulnerability gating and rollback for Docker
images. No paid registry is available and no credentials may be
introduced; CI publish (GHCR) lives in PR #190 and is not touched.

## Decision
Implement a provider-neutral, declaration-only policy layer in
`src/image_lifecycle/`: repository/tag/digest naming rules
(release semver and `sha-<commit>` are immutable kinds; `latest`
and friends are mutable and blocked in production), production
pinned by `sha256:` digest with declared provenance, vulnerability
gates over *declared* scan results (absent scan or count = unknown
and blocking, never assumed clean), same-digest promotion decisions,
retention planning that only proposes cleanup candidates
(production/release/recent images protected, unknown age goes to
review) and rollback candidates limited to images declared healthy.

## Consequences
Nothing contacts a registry, pushes, pulls, deletes or reads a
credential; cost stays 0.0 local. Real scanning/publishing remains
the CI's job (#123/#190); this layer decides whether a declared
image may be published or promoted and what may be cleaned up,
with human approval for every destructive step.
