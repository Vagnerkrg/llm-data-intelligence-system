# Cloud security hardening architecture (issue #130)

Flow: Internet → edge (TLS + authentication) → application → private data
services (database, storage, cache) → observability/audit. Registry,
observability, secrets and internal services stay private. Access policies
cover human, service, workload, CI/CD, runtime, admin and developer
principals with least privilege; admin needs MFA, independent approval and a
short session. Controls cover scanning, monitoring, backup security, audit
and compromise/emergency procedures, each with fresh evidence or a justified
not-applicable. Encryption at rest/in transit and key/secret/credential
rotation are declared, never assumed. Cost: 0.0 local.
