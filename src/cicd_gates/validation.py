"""Gate validation over a declared pipeline spec + inventory (#123).

Fail-closed: no declaration, a missing required gate, an advisory
gate (unless config allows it), a deploy job that does not depend
(transitively) on test/build jobs, production without a declared
approval environment, a literal secret, write-all permissions or a
pull_request_target trigger all block the verdict. Warnings cover
hygiene (no timeout/concurrency, unpinned actions, :latest tag).
Nothing here runs or edits a pipeline.
"""
from __future__ import annotations

from .config import GATE_MODES, REQUIRED_GATES, SECRET_FIELD_HINTS, CicdConfig
from .inventory import analyze_workflow_text


def _reject_secret_fields(obj, path=""):
    if isinstance(obj, dict):
        for key, value in obj.items():
            if str(key).lower() in SECRET_FIELD_HINTS:
                raise ValueError(f"secret value field rejected: {path}{key}")
            _reject_secret_fields(value, f"{path}{key}.")
    elif isinstance(obj, list):
        for item in obj:
            _reject_secret_fields(item, path)


def _ancestors(jobs: dict, name: str) -> set:
    seen, stack = set(), list(jobs.get(name, {}).get("needs", []))
    while stack:
        cur = stack.pop()
        if cur in seen:
            continue
        seen.add(cur)
        stack.extend(jobs.get(cur, {}).get("needs", []))
    return seen


def validate_pipeline(payload: dict, config: CicdConfig) -> dict:
    payload = payload or {}
    _reject_secret_fields(payload)
    spec = payload.get("spec") or {}
    workflow_text = payload.get("workflow_text") or ""
    declared = {}
    for gate in spec.get("gates") or []:
        if isinstance(gate, dict) and gate.get("id"):
            declared[str(gate["id"])] = str(gate.get("mode", "absent")).lower()

    if not declared and not workflow_text:
        return {"verdict": "insufficient data", "findings": [],
                "gates": {}, "inventory": None, "cost": 0.0,
                "reason": "no pipeline declaration provided"}

    findings = []

    def add(level, code, detail):
        findings.append({"level": level, "code": code, "detail": detail})

    gates = {}
    for gate_id, stage in REQUIRED_GATES.items():
        mode = declared.get(gate_id, "absent")
        if mode not in GATE_MODES:
            add("error", "gate_mode_invalid", f"{gate_id}: mode {mode!r}")
            mode = "absent"
        gates[gate_id] = {"stage": stage, "mode": mode}
        if mode == "absent":
            add("error", "gate_missing", f"{gate_id} ({stage}) not declared")
        elif mode == "advisory" and not config.allow_advisory_gates:
            add("error", "gate_advisory",
                f"{gate_id} ({stage}) is advisory, not blocking")
    for gate_id in declared:
        if gate_id not in REQUIRED_GATES:
            add("warning", "gate_unknown", f"unknown gate declared: {gate_id}")

    inventory = analyze_workflow_text(workflow_text) if workflow_text else None
    if inventory is not None:
        jobs = inventory["jobs"]
        if inventory["job_count"] > config.max_jobs:
            add("error", "too_many_jobs",
                f"{inventory['job_count']} jobs > max {config.max_jobs}")
        if inventory["permissions_write_all"]:
            add("error", "permissions_write_all",
                "workflow grants write-all permissions")
        if "pull_request_target" in inventory["triggers"]:
            add("error", "pull_request_target",
                "pull_request_target runs with base-repo secrets")
        for name in inventory["literal_secret_names"]:
            add("error", "literal_secret",
                f"literal secret-like value assigned to {name} (name only)")
        for job_name, job in jobs.items():
            for need in job["needs"]:
                if need not in jobs:
                    add("error", "needs_unknown_job",
                        f"{job_name} needs unknown job {need}")
            if job_name.startswith("deploy"):
                anc = _ancestors(jobs, job_name)
                if not any("test" in a for a in anc):
                    add("error", "deploy_without_tests",
                        f"{job_name} does not depend on a test job")
                if not any("build" in a for a in anc):
                    add("error", "deploy_without_build",
                        f"{job_name} does not depend on a build job")
            if job["continue_on_error"] and any(
                    k in job_name for k in ("test", "security", "lint")):
                add("warning", "gate_continue_on_error",
                    f"{job_name} tolerates failure (continue-on-error)")
        prod = [n for n, j in jobs.items()
                if j.get("environment") == "production"]
        if prod and not spec.get("production_approval_declared"):
            add("error", "production_approval_undeclared",
                "production environment present but approval not declared")
        if inventory["uses_latest_tag"]:
            add("warning", "latest_tag",
                ":latest used; immutable tag must be the promoted reference")
        for action in inventory["unpinned_actions"]:
            add("warning", "action_unpinned", f"action not pinned: {action}")
        if not inventory["has_timeout"]:
            add("warning", "no_timeout", "no timeout-minutes declared")
        if not inventory["has_concurrency"]:
            add("warning", "no_concurrency",
                "no concurrency guard declared")

    errors = [f for f in findings if f["level"] == "error"]
    return {"verdict": "blocked" if errors else "ready",
            "findings": findings, "gates": gates,
            "inventory": inventory, "cost": 0.0}
