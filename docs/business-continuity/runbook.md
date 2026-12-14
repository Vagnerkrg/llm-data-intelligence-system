# Business Continuity Runbook (V1.32 #161)

Companion to the disaster recovery runbook (#152). DR restores the
system; this runbook runs the incident around it.

## 1. Declare the plan inputs

Set in `.env` (all optional; undeclared = "insufficient data"):

- `LLM_BC_FUNCTIONS` — comma-separated critical functions.
- `LLM_BC_ACTIVATION_THRESHOLD_MINUTES` — downtime before activation
  is recommended.
- `LLM_BC_UPDATE_INTERVAL_MINUTES` — cadence of incident updates.

Review the plan: `python scripts/bc_report.py plan` (exit 2 means
declared data is missing, not a tool error).

## 2. When an incident starts

1. Evaluate activation: `POST /api/v1/bc/activation` with severity,
   downtime and critical functions down.
2. Assign roles (incident lead, technical lead, communications lead,
   scribe). Unassigned roles are gaps — fill them explicitly.
3. Check dependency impact before acting: which functions lose
   service, and is there a declared fallback?
4. Draft the first update per audience (`POST /api/v1/bc/draft`).
   Drafts require human approval; send through the channel the
   operator chose. Never invent cause or ETA.

## 3. During the incident

- Update at the declared interval, even if the update is
  "under investigation".
- Technical recovery follows the DR runbook (#152): verify backup,
  restore with explicit approval, drill-proven steps only.

## 4. Return to operation

Complete every checklist item (`POST /api/v1/bc/return-to-operation`):
critical functions healthy, data integrity verified via DR,
monitoring normal, stakeholders notified, timeline recorded,
follow-ups opened. The checklist never auto-completes.
