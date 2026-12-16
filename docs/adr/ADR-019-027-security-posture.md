# ADR-019-027 — Declared technical security posture (issue #148)

## Decision
Evaluate declared posture snapshots (identity, network, storage,
database, containers, API, secrets, configuration, dependencies) with a
deterministic rule catalog. Findings follow a sequential lifecycle and
can only resolve against a newer validation snapshot where the rule no
longer fires. Exceptions need an independent approver and expire within
90 days. Drift compares consecutive declared snapshots. The gate blocks
on open critical findings (and high in production) and fails closed as
"insufficient data" when declarations are missing, stale or thin.

## Boundaries
No external scan, cloud API, registry or vulnerability index is queried;
known vulnerabilities are only what a reporter declares. Secret values
are rejected, never stored. Scores describe declared posture only and
never prove the system is secure. Compliance/audit governance (#139),
network segmentation (#156) and multi-environment config parity (#144)
remain separate layers.

## Consequences
Stdlib only, provider-neutral, local cost 0.0. A future scanner can feed
the same snapshot format without changing lifecycle, gate or reports.
