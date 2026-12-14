"""CLI report for issue #130. Exit 0 only when the declared baseline is ready."""
from __future__ import annotations
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.cloud_security_hardening.config import CloudSecurityConfig
from src.cloud_security_hardening.platform import CloudSecurityPlatform
from src.cloud_security_hardening.reports import build_report

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    kind = argv[0] if argv else "summary"
    platform = CloudSecurityPlatform(CloudSecurityConfig.from_env())
    print(json.dumps(build_report(kind, platform), indent=2, sort_keys=True))
    return 0 if platform.evaluate()["ready"] else 2

if __name__ == "__main__":
    raise SystemExit(main())
