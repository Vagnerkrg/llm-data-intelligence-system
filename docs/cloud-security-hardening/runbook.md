# Runbook — cloud security baseline

1. Declare services by zone/exposure, policies by principal, controls with
   evidence references, and key management/rotation.
2. Run `python scripts/cloud_security_report.py gaps` (exit 2 until ready).
3. Fix blockers in the real infrastructure first, then update declarations;
   never declare a control that is not actually in place.
4. On compromise, follow the declared emergency/credential/secret/
   infrastructure procedures and rotate affected credentials first.
No secret values belong in declarations, evidence references or logs.
