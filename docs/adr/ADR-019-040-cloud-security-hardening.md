# ADR-019-040 — Declared cloud security hardening baseline

Issue #130. Provider-neutral and free/local: zones and trust boundaries,
public/private services, least-privilege policies, identity principals,
encryption and rotation declarations, scanning/monitoring/procedure controls.

Decision: record and validate declarations with a fail-closed gate. No scan,
IAM/firewall change, cloud call, secret value or paid service. A ready gate
means the declared baseline is complete and fresh; it does not prove the
infrastructure is secure. Complements #148/#156/#121/#120/#124.
