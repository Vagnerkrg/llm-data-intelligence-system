#!/usr/bin/env python3
"""Print a capacity report as JSON (V1.32 #150).

Usage: python scripts/capacity_report.py [daily|weekly|monthly|forecast|efficiency]
Reads stored samples from LLM_CAP_DATA_DIR; prints "insufficient
data" reports honestly when nothing was recorded yet.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.capacity.config import load_capacity_config
from src.capacity.platform import CapacityPlatform
from src.capacity.reports import REPORT_NAMES


def main(argv: list[str]) -> int:
    name = argv[1] if len(argv) > 1 else "daily"
    if name not in REPORT_NAMES:
        print(f"unknown report {name!r}; choose from {REPORT_NAMES}", file=sys.stderr)
        return 2
    platform = CapacityPlatform(load_capacity_config())
    print(json.dumps(platform.report(name), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
