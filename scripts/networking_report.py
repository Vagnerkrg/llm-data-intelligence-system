"""CLI: print the networking dashboard/report as JSON (local model)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.networking.platform import NetworkingPlatform
from src.networking.reports import REPORT_NAMES, build_report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", default="health",
                        choices=list(REPORT_NAMES))
    args = parser.parse_args()
    print(json.dumps(build_report(NetworkingPlatform(), args.report),
                     indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
