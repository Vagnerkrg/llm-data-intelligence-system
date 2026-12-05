#!/bin/sh
# V1.32 (#153) — container entrypoint.
#
# Fail-closed startup gate: validate the runtime configuration before
# the server accepts any traffic. In staging/production an invalid
# config (missing API key, debug on, audit logging disabled, ...) stops
# the container instead of serving errors; in development it only warns
# unless --strict is given, and --strict is always given here.
set -eu

python -m src.config.runtime --strict

exec uvicorn src.api.app:app --host 0.0.0.0 --port "${PORT:-8000}"
