# Security posture architecture (issue #148)

Declared snapshot -> deterministic rules -> findings -> lifecycle ->
exceptions -> score/dashboard -> deployment gate; consecutive snapshots
-> drift. Categories: identity, network, storage, database, containers,
api, secrets, configuration, dependencies. Environments: development,
testing, staging, production (debug findings suppressed only in
development). Coverage below 80% of categories or a snapshot older than
72h yields "insufficient data" and a blocked gate. Secret-like fields
and values are rejected; only posture booleans about secrets are stored.
