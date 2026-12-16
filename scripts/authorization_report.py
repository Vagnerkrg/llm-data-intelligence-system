"""CLI report for issue #93. Exit 0 only when the baseline is ready."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.authorization.config import AuthorizationConfig
from src.authorization.platform import AuthorizationPlatform
from src.authorization.reports import summary_report


def main() -> int:
    platform = AuthorizationPlatform(AuthorizationConfig.from_env())
    report = summary_report(platform)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["ready"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
