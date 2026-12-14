#!/usr/bin/env python3
"""Validate a declared compose spec JSON file (issue #122).
Usage: compose_local_report.py [spec.json]  (no file -> insufficient data)
Exit 0 only when verdict is ready; 2 otherwise. Docker is not run."""
import json,sys
sys.path.insert(0,".")
from src.compose_local.platform import ComposeLocalPlatform
def main(argv):
    payload={}
    if len(argv)>1:
        with open(argv[1],encoding="utf-8") as fh: payload={"spec":json.load(fh)}
    result=ComposeLocalPlatform().validate(payload)
    print(json.dumps(result,indent=2,ensure_ascii=False))
    return 0 if result["verdict"]=="ready" else 2
if __name__=="__main__": raise SystemExit(main(sys.argv))
