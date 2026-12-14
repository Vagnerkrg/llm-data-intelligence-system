"""CLI: service communication design report (issue #133).

Exit 0 when the declared registry is ok, 2 on insufficient data or
violations. Reads LLM_SVC_* declarations; opens no connections.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.service_comm.platform import ServiceCommPlatform  # noqa: E402
from src.service_comm.reports import build_report  # noqa: E402


def main() -> int:
    platform = ServiceCommPlatform()
    dashboard = platform.dashboard()
    print(json.dumps(build_report("summary", dashboard),
                     ensure_ascii=False, indent=2))
    return 0 if dashboard["status"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(main())
