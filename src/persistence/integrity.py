"""Integrity and write-failure policy checks (issue #134).

Checksum manifests are validated as declared data (sha256 hex
format and declared-vs-actual comparison supplied by the caller);
retry is allowed only for idempotent writes with an idempotency
key. No storage is read or written here.
"""
from __future__ import annotations

import re

_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def validate_manifest(records: list) -> dict:
    """records: [{"id": ..., "sha256": declared, "actual_sha256": ...}]"""
    if not records:
        return {"status": "insufficient data", "checked": 0,
                "mismatches": []}
    mismatches = []
    for record in records:
        declared = str(record.get("sha256", "")).lower()
        if not _SHA256.match(declared):
            mismatches.append({"id": record.get("id"),
                               "reason": "invalid sha256 format"})
        elif record.get("actual_sha256") is not None and \
                str(record["actual_sha256"]).lower() != declared:
            mismatches.append({"id": record.get("id"),
                               "reason": "checksum mismatch"})
    return {"status": "violations" if mismatches else "ok",
            "checked": len(records), "mismatches": mismatches}


def write_policy(profile: dict) -> dict:
    """Declared timeout/retry policy for writes of one data type."""
    timeout_ms = profile.get("write_timeout_ms")
    retries = profile.get("write_max_retries", 0)
    violations = []
    if timeout_ms is None:
        return {"data_type": profile.get("data_type"),
                "status": "insufficient data",
                "reason": "write_timeout_ms not declared"}
    if timeout_ms <= 0:
        violations.append("write_timeout_ms must be > 0")
    if retries and not profile.get("idempotent_writes"):
        violations.append(
            "retries require idempotent writes with idempotency key")
    if retries and retries > 3:
        violations.append("write_max_retries above ceiling of 3")
    return {"data_type": profile.get("data_type"),
            "status": "violations" if violations else "ok",
            "timeout_ms": timeout_ms, "max_retries": retries,
            "violations": violations}
