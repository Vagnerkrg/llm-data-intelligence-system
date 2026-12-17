#!/usr/bin/env python3
"""UI system status report CLI (#114). Exit 0 only when ready."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.ui_system_status.config import UiSystemStatusConfig  # noqa: E402
from src.ui_system_status.platform import UiSystemStatusPlatform  # noqa: E402
from src.ui_system_status.reports import summary_report  # noqa: E402


def main() -> int:
    platform = UiSystemStatusPlatform(UiSystemStatusConfig.from_env())
    report = summary_report(platform)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["gate"]["ready"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
