# Container runtime contract (#120)

## Current state (verified in repo)
- Dockerfile: multi-stage `python:3.12-slim`, non-root `appuser` (uid
  10001), `HEALTHCHECK` on `/health` (30s/5s/20s/3 retries), exec-form
  `ENTRYPOINT` -> `docker/entrypoint.sh` runs the fail-closed config gate
  then `exec uvicorn` (PID 1 receives SIGTERM).
- docker-compose.yml: healthcheck, `restart: unless-stopped`, secrets only
  via `.env`, HF cache volume.
- Gaps: no resource limits, writable root filesystem, capabilities not
  dropped, no `no-new-privileges`, no `stop_grace_period`, no
  `.dockerignore` in the repo.

## Contract validation
`src/container_runtime/` validates a declared contract and statically
analyzes Dockerfile/compose text. Verdicts: `compliant`,
`non_compliant`, or `insufficient data` (fail-closed gate). API:
`/api/v1/container-runtime/{summary,gate,validate,analyze}` (wiring
pending integration). CLI: `scripts/container_runtime_report.py`
(exit 0 only when the gate allows, 2 otherwise).

## Proposed compose hardening (apply deliberately, not in this change)
```yaml
    read_only: true
    tmpfs:
      - /tmp
    cap_drop:
      - ALL
    security_opt:
      - no-new-privileges:true
    stop_grace_period: 30s
    mem_limit: 2g
    cpus: 1.5
    pids_limit: 256
```
Plus a `.dockerignore` excluding `.git`, `.env`, caches and local data.
Validate with the existing deploy pipeline before relying on it: the HF
cache volume and any writable paths must keep working under read-only root.
