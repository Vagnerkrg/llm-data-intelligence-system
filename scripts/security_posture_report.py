#!/usr/bin/env python3
"""Declared security posture report CLI. Exit 0 only when the gate
allows; exit 2 for block or insufficient data. No external scan runs."""
import argparse, json, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.security_posture.platform import SecurityPosturePlatform
from src.security_posture.reports import REPORT_KINDS, build_report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind",default="summary",choices=REPORT_KINDS)
    parser.add_argument("--environment",default="production")
    args=parser.parse_args()
    platform=SecurityPosturePlatform()
    print(json.dumps(build_report(args.kind,platform,args.environment),indent=2,sort_keys=True))
    return 0 if platform.gate(args.environment)["decision"]=="allow" else 2

if __name__=="__main__":
    raise SystemExit(main())
