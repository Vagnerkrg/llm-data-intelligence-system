# Security posture runbook

1. Declare a fresh snapshot per environment (all nine categories).
2. Triage critical/high findings first; assign an owner and due date.
3. Remediate, then declare a newer validation snapshot; resolve only
   when the rule no longer fires there.
4. Exceptions: reason, compensating controls, independent approver,
   expiry within 90 days. Expired exceptions stop shielding the gate.
5. Gate blocked or "insufficient data" means do not deploy to
   production until findings are resolved/excepted or posture is
   re-declared. A passing gate is not proof of security.
