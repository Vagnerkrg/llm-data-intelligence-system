#!/usr/bin/env python3
"""End-to-End Cognitive User Flow report CLI (#117). Exit 0 only when ready."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.ui_e2e_flow.config import UiE2eFlowConfig  # noqa: E402
from src.ui_e2e_flow.platform import UiE2eFlowPlatform  # noqa: E402
from src.ui_e2e_flow.reports import summary_report  # noqa: E402


def main() -> int:
    platform = UiE2eFlowPlatform(UiE2eFlowConfig.from_env())
    report = summary_report(platform)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["gate"]["ready"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
