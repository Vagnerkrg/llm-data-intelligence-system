"""CLI: database dashboard/report as JSON.

Exit 2 when health is "insufficient data" (honest, nothing declared).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.database.platform import DatabasePlatform  # noqa: E402
from src.database.reports import REPORT_NAMES, build_report  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", choices=REPORT_NAMES)
    args = parser.parse_args()
    platform = DatabasePlatform()
    if args.report:
        print(json.dumps(build_report(platform, args.report), indent=2))
        return 0
    dash = platform.dashboard()
    print(json.dumps(dash, indent=2))
    return 2 if dash["health"]["status"] == "insufficient data" else 0


if __name__ == "__main__":
    raise SystemExit(main())
