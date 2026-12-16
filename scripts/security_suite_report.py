#!/usr/bin/env python3
"""Security suite report CLI (#99). Exit 0 only when gate ready."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.security_suite.config import SecuritySuiteConfig  # noqa: E402
from src.security_suite.platform import SecuritySuitePlatform  # noqa: E402
from src.security_suite.reports import summary_report  # noqa: E402


def main() -> int:
    platform = SecuritySuitePlatform(SecuritySuiteConfig.from_env())
    report = summary_report(platform)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["gate"]["ready"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
