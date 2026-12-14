#!/usr/bin/env python3
"""Declared deployment-environment readiness report (issue #125).
Exit 0 only when every declared environment is ready; 2 otherwise
(including no declarations: insufficient data)."""
import json,sys
sys.path.insert(0,".")
from src.deployment_env.platform import DeploymentEnvPlatform
def main():
    d=DeploymentEnvPlatform().dashboard()
    print(json.dumps(d,ensure_ascii=False,indent=2))
    if not d["declared"] or d["blocked"]: return 2
    return 0
if __name__=="__main__": raise SystemExit(main())
