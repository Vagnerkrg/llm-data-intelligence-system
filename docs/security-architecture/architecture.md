# Security & Governance Architecture (issue #91)

Flow: User → Authentication → Authorization → API → Input Validation →
Application Layer → Agent Runtime → Cognitive Pipeline → Observability →
Audit / Governance. Security is cross-cutting and independent from
business logic: authentication, authorization, access control, input
security, secrets, data protection, audit, tool governance, cognitive
governance and security observability boundaries.

Principles: security by design, least privilege, defense in depth, fail
secure, zero implicit privilege, explicit access policies, externalized
secrets, sensitive-data minimization, secure logging, auditable
operations, traceable security events, explicit tool permissions,
controlled cognitive/evolution actions, observable decisions.

Relations declared for API, Agent Runtime, Observability, Memory,
Knowledge, Cognitive Learning and Autonomous Evolution. Policies cover
secrets, sensitive data, logging, audit, retention, access, tool
execution, cognitive operations, evolution, security events, failure
handling, secure configuration, UI/deployment preparation and V1.29
compatibility. The Security Context shape (subject reference, roles,
scopes, method, validity) rejects wildcard scopes.

This baseline declares and validates the architecture; it does not
enforce runtime controls and "ready" does not prove security.
