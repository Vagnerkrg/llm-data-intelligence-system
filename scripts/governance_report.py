#!/usr/bin/env python3
"""Governance report CLI (#98). Exit 0 only when gate ready."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.governance.config import GovernanceConfig  # noqa: E402
from src.governance.platform import GovernancePlatform  # noqa: E402
from src.governance.reports import summary_report  # noqa: E402


def main() -> int:
    platform = GovernancePlatform(GovernanceConfig.from_env())
    report = summary_report(platform)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["gate"]["ready"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
