#!/usr/bin/env python3
"""Print the HA summary report. Exit 0 only when redundant."""
from __future__ import annotations

import sys

from src.ha.platform import HAPlatform
from src.ha.reports import build_report


def main() -> int:
    platform = HAPlatform()
    dashboard = platform.dashboard()
    print(build_report("summary", dashboard)["text"])
    return 0 if dashboard["ha_status"] == "redundant" else 2


if __name__ == "__main__":
    sys.exit(main())
