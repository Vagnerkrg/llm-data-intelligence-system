#!/usr/bin/env python3
"""Telemetry policy report CLI (issue #135).

Exit 0 only when the declared policy verdict is ok; exit 2 when
data is insufficient or violations exist. Nothing is exported.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.telemetry.platform import TelemetryPlatform  # noqa: E402
from src.telemetry.reports import build_report  # noqa: E402


def main(argv: list[str]) -> int:
    kind = argv[1] if len(argv) > 1 else "summary"
    platform = TelemetryPlatform()
    assessment = platform.assess()
    print(json.dumps(build_report(kind, assessment),
                     ensure_ascii=False, indent=2))
    return 0 if assessment["verdict"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
