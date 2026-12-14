#!/usr/bin/env python3
"""Image lifecycle report CLI (issue #124). Exit 0 only when the
dashboard is ok with no blocked declared image; 2 otherwise."""
import json,sys
sys.path.insert(0,".")
from src.image_lifecycle.platform import ImageLifecyclePlatform
from src.image_lifecycle.reports import build_report

def main(argv=None):
    argv=list(sys.argv[1:] if argv is None else argv)
    kind=argv[0] if argv else "dashboard"
    platform=ImageLifecyclePlatform()
    result=build_report(kind,platform)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    dash=platform.dashboard()
    return 0 if dash.get("status")=="ok" and dash.get("blocked")==0 else 2

if __name__=="__main__":
    raise SystemExit(main())
