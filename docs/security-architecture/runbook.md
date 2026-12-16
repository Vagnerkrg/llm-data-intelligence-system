# Runbook — Security Architecture baseline

1. Declare each boundary/relation/principle/policy with owner and
   description; boundaries also need enforcement point, deny-by-default
   and fail-secure failure mode.
2. A second person approves; reviews older than
   `LLM_SECURITY_ARCH_REVIEW_MAX_AGE_DAYS` (default 180) block readiness.
3. `python scripts/security_architecture_report.py gaps` lists blockers;
   exit 0 only when ready, otherwise 2. Empty = "insufficient data".
4. Never put secret values in declarations — they are rejected.
