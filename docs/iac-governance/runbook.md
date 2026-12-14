# IaC Governance runbook (issue #131)

1. Declare modules for all nine categories with owner, source reference,
   pinned version and the mandatory tags.
2. Declare development, staging and production with modules, variables
   (non-secret only), outputs, secret references and state management.
3. For each infrastructure change, declare the plan (diff + four validations)
   before apply; production needs independent approval, and destroy/replace
   in production needs explicit destroy approval. Apply itself stays in the
   existing pipeline (#126) — this module only governs the declaration.
4. Record drift observations after each apply and on the drift cadence;
   unresolved drift blocks the gate until a clean observation supersedes it.
5. Refresh reproducibility evidence from a clean environment at least every
   90 days per environment.
6. Check the gate: `python scripts/iac_governance_report.py gate`
   (exit 0 = ready, 2 = blocked/insufficient data). Never paste secret values
   into declarations — references only.
