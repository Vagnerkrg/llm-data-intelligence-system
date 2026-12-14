"""Static inventory of a declared workflow text (issue #123).

A small indentation-aware line parser: enough to list jobs, their
`needs` chain, environments, actions used, run commands,
continue-on-error steps and secret *names* referenced. Secret values
are never extracted; a literal-looking secret assignment is flagged
by name only. This is inventory, not a YAML engine and not a CI run.
"""
from __future__ import annotations

import re

_JOB_RE = re.compile(r"^  ([A-Za-z0-9_-]+):\s*$")
_NEEDS_RE = re.compile(r"^\s+needs:\s*(.+)$")
_ENV_RE = re.compile(r"^\s+environment:\s*(\S+)\s*$")
_USES_RE = re.compile(r"^\s+-?\s*uses:\s*(\S+)\s*$")
_RUN_RE = re.compile(r"^\s+-?\s*run:\s*(.*)$")
_SECRET_REF_RE = re.compile(r"secrets\.([A-Za-z0-9_]+)")
_LITERAL_SECRET_RE = re.compile(
    r"^\s*([A-Za-z0-9_]*(?:KEY|TOKEN|SECRET|PASSWORD|PASSWD)[A-Za-z0-9_]*)\s*:\s*"
    r"(?!\$\{\{)(?!\s*$)(.+)$", re.IGNORECASE)
_TRIGGER_RE = re.compile(r"^  (push|pull_request|pull_request_target|"
                         r"workflow_dispatch|schedule|release):\s*$")


def analyze_workflow_text(text: str) -> dict:
    jobs: dict[str, dict] = {}
    triggers: list[str] = []
    secret_refs: set[str] = set()
    literal_secret_names: list[str] = []
    permissions_write_all = False
    section = None
    current = None
    for raw in (text or "").splitlines():
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if re.match(r"^(on|true):\s*$", line):
            section, current = "on", None
            continue
        if re.match(r"^jobs:\s*$", line):
            section, current = "jobs", None
            continue
        if re.match(r"^[A-Za-z_]+:", line):
            section, current = None, None
            if line.startswith("permissions:") and "write-all" in line:
                permissions_write_all = True
            continue
        if "write-all" in line and "permissions" in line:
            permissions_write_all = True
        secret_refs.update(_SECRET_REF_RE.findall(line))
        m = _LITERAL_SECRET_RE.match(line)
        if m and "${{" not in m.group(2):
            literal_secret_names.append(m.group(1))
        if section == "on":
            t = _TRIGGER_RE.match(line)
            if t:
                triggers.append(t.group(1))
        if section == "jobs":
            j = _JOB_RE.match(line)
            if j:
                current = j.group(1)
                jobs[current] = {"needs": [], "environment": None,
                                 "uses": [], "runs": [],
                                 "continue_on_error": False}
                continue
            if current is None:
                continue
            job = jobs[current]
            n = _NEEDS_RE.match(line)
            if n:
                needs = n.group(1).strip().strip("[]")
                job["needs"] = [x.strip() for x in needs.split(",") if x.strip()]
            e = _ENV_RE.match(line)
            if e:
                job["environment"] = e.group(1)
            u = _USES_RE.match(line)
            if u:
                job["uses"].append(u.group(1))
            r = _RUN_RE.match(line)
            if r and r.group(1).strip() not in ("|", ">"):
                job["runs"].append(r.group(1).strip())
            if "continue-on-error: true" in line:
                job["continue_on_error"] = True
    return {
        "jobs": jobs,
        "job_count": len(jobs),
        "triggers": triggers,
        "secret_ref_names": sorted(secret_refs),
        "literal_secret_names": sorted(set(literal_secret_names)),
        "permissions_write_all": permissions_write_all,
        "has_concurrency": "concurrency:" in (text or ""),
        "has_timeout": "timeout-minutes:" in (text or ""),
        "uses_latest_tag": bool(re.search(r":latest\b", text or "")),
        "unpinned_actions": sorted({
            u for job in jobs.values() for u in job["uses"]
            if "@" not in u or u.rsplit("@", 1)[-1] in ("main", "master", "latest")}),
    }
