#!/usr/bin/env python3
"""Print the business continuity plan/dashboard as JSON (V1.32 #161).

Usage: python scripts/bc_report.py [plan|dashboard|metrics]
Exit 2 when the report has insufficient data (honest, not an error
in the tool). Declared inputs come from LLM_BC_* env vars only.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.bc.platform import BusinessContinuityPlatform  # noqa: E402
from src.bc.reports import REPORT_NAMES, build_report  # noqa: E402


def main(argv: list[str]) -> int:
    name = argv[1] if len(argv) > 1 else "plan"
    if name not in REPORT_NAMES:
        print(f"unknown report: {name}; choose from {REPORT_NAMES}",
              file=sys.stderr)
        return 2
    report = build_report(BusinessContinuityPlatform(), name)
    print(json.dumps(report, indent=2))
    if report.get("status") == "insufficient data":
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
