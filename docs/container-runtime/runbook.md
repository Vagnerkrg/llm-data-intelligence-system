# Runbook — container runtime contract

1. Declare the contract for the service/environment (owner + declared_by).
2. `POST /api/v1/container-runtime/validate` or record via the platform;
   fix every `fail` finding; `unknown` means declare it, never assume it.
3. `POST /api/v1/container-runtime/analyze` with Dockerfile/compose text
   after any change to those files.
4. Gate: `GET /api/v1/container-runtime/gate` or
   `python scripts/container_runtime_report.py` (exit 2 = blocked).
5. Never put secret values in a declaration — names/references only;
   secret-like fields are rejected.
