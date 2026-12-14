#!/usr/bin/env python3
"""Secrets inventory report CLI. Exit 0 only when healthy; exit 2 for
action required or insufficient data. References only, never values."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.secrets_management.platform import SecretsPlatform
from src.secrets_management.reports import build_report

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", default="summary",
                        choices=["summary", "inventory", "rotation",
                                 "expiry"])
    args = parser.parse_args()
    platform = SecretsPlatform()
    print(json.dumps(build_report(args.kind, platform),
                     indent=2, sort_keys=True))
    return 0 if platform.dashboard()["verdict"] == "healthy" else 2

if __name__ == "__main__":
    raise SystemExit(main())
