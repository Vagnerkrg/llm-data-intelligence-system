"""Print an autoscaling report as JSON (V1.32 #160).

Usage: python scripts/autoscaling_report.py [report-name]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.autoscaling.platform import AutoscalingPlatform  # noqa: E402
from src.autoscaling.reports import REPORT_NAMES  # noqa: E402


def main(argv: list[str]) -> int:
    name = argv[1] if len(argv) > 1 else "autoscaling"
    if name not in REPORT_NAMES:
        print(f"unknown report: {name}; choose from {REPORT_NAMES}",
              file=sys.stderr)
        return 2
    print(json.dumps(AutoscalingPlatform().report(name),
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
