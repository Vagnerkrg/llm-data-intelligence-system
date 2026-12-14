"""CLI: data & persistence architecture report (issue #134).

Exit 0 when the declared architecture is ok, 2 on insufficient
data or violations. Reads LLM_PERSIST_* declarations; connects
to nothing.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.persistence.platform import PersistencePlatform  # noqa: E402
from src.persistence.reports import build_report  # noqa: E402


def main() -> int:
    platform = PersistencePlatform()
    dashboard = platform.dashboard()
    print(json.dumps(build_report("summary", dashboard),
                     ensure_ascii=False, indent=2))
    return 0 if dashboard["status"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(main())
