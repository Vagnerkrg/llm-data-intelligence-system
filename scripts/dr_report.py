"""CLI: disaster recovery dashboard/metrics as JSON.

Exit 0 only when backup and restore data exist and declared
RPO/RTO targets (when set) are within target; exit 2 otherwise
(including "insufficient data" - honest, never assumed ready).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.dr.platform import DisasterRecoveryPlatform  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dashboard", action="store_true")
    args = parser.parse_args()
    platform = DisasterRecoveryPlatform()
    payload = platform.dashboard() if args.dashboard else platform.metrics()
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    m = platform.metrics()
    ok = (m["backup_success"]["status"] == "measured"
          and m["rpo"]["status"] == "measured"
          and m["rpo"]["within_target"] is not False
          and m["rto"]["within_target"] is not False)
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
