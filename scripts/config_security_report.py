#!/usr/bin/env python3
"""Config-security report CLI (issue #95). Exit 0 only when gate ready."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config_security.config import ConfigSecurityConfig  # noqa: E402
from src.config_security.platform import ConfigSecurityPlatform  # noqa: E402
from src.config_security.reports import summary_report  # noqa: E402


def main() -> int:
    platform = ConfigSecurityPlatform(ConfigSecurityConfig.from_env())
    report = summary_report(platform)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["gate"]["ready"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
