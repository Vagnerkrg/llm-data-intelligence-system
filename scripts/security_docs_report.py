#!/usr/bin/env python3
"""Security documentation report CLI (#100). Exit 0 only when ready."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.security_docs.config import SecurityDocsConfig  # noqa: E402
from src.security_docs.platform import SecurityDocsPlatform  # noqa: E402
from src.security_docs.reports import summary_report  # noqa: E402


def main() -> int:
    platform = SecurityDocsPlatform(SecurityDocsConfig.from_env())
    report = summary_report(platform)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["gate"]["ready"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
