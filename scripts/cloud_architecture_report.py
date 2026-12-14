#!/usr/bin/env python3
import json, sys
sys.path.insert(0, ".")
from src.cloud_architecture import CloudArchitecturePlatform
def main():
    p=CloudArchitecturePlatform()
    print(json.dumps(p.summary(),ensure_ascii=False,indent=2))
    return 0 if p.gate()["allowed"] else 2
if __name__=="__main__": raise SystemExit(main())
