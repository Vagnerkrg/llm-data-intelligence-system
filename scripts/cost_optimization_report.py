#!/usr/bin/env python3
"""Cost optimization report CLI. Exit 2 when data is insufficient."""
import argparse, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.cost_optimization.platform import CostOptimizationPlatform
from src.cost_optimization.reports import build_report

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", default="summary",
                        choices=["summary","opportunities","savings","exceptions","reviews"])
    args = parser.parse_args()
    report = build_report(args.kind, CostOptimizationPlatform())
    print(json.dumps(report, indent=2, sort_keys=True))
    return 2 if "insufficient data" in json.dumps(report) else 0

if __name__ == "__main__":
    raise SystemExit(main())
