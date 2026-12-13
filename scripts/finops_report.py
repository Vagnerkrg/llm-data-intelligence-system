#!/usr/bin/env python3
"""Print a FinOps report from declared local records (V1.32 #162).

Usage: python scripts/finops_report.py [report-name] [--month YYYY-MM]
Costs come only from declared amounts; local records cost 0.0
unless the operator declared otherwise.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.finops.platform import FinOpsPlatform
from src.finops.reports import REPORT_NAMES


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", nargs="?", default="daily_cost",
                        choices=REPORT_NAMES)
    parser.add_argument("--month", default=None)
    args = parser.parse_args()
    platform = FinOpsPlatform()
    print(json.dumps(platform.report(args.report, args.month),
                     indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
