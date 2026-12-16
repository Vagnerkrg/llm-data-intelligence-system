"""CLI report for issue #91. Exit 0 only when architecture is ready."""
from __future__ import annotations
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.security_architecture.config import SecurityArchitectureConfig
from src.security_architecture.platform import SecurityArchitecturePlatform
from src.security_architecture.reports import build_report

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    kind = argv[0] if argv else "summary"
    platform = SecurityArchitecturePlatform(SecurityArchitectureConfig.from_env())
    print(json.dumps(build_report(kind, platform), indent=2, sort_keys=True))
    return 0 if platform.evaluate()["ready"] else 2

if __name__ == "__main__":
    raise SystemExit(main())
