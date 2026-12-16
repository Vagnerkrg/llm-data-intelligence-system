#!/usr/bin/env python3
"""Audit trail report CLI (#97). Exit 0 only when gate ready."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.audit_trail.config import AuditTrailConfig  # noqa: E402
from src.audit_trail.platform import AuditTrailService  # noqa: E402
from src.audit_trail.reports import summary_report  # noqa: E402


def main() -> int:
    service = AuditTrailService(AuditTrailConfig.from_env())
    report = summary_report(service)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["gate"]["ready"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
