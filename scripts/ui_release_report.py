#!/usr/bin/env python3
"""UI Release Readiness report CLI (#118). Exit 0 only when ready.

Optional: --scan <frontend-dir> runs the static hardening scan and
includes findings (rule/file/line only, never matched values).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.ui_release.config import UiReleaseConfig  # noqa: E402
from src.ui_release.platform import UiReleasePlatform  # noqa: E402
from src.ui_release.reports import summary_report  # noqa: E402
from src.ui_release.scanner import scan_frontend  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scan", default=None,
                        help="frontend directory to scan statically")
    args = parser.parse_args()
    platform = UiReleasePlatform(UiReleaseConfig.from_env())
    report = summary_report(platform)
    if args.scan:
        report["scan"] = scan_frontend(args.scan)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["gate"]["ready"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
