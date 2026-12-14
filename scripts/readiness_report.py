#!/usr/bin/env python3
"""Print the readiness verdict for an environment (V1.32 #163).

Exit code 0 only when the verdict is "ready"; 2 otherwise, so CI
can use it as a gate without parsing output.
"""
from __future__ import annotations

import argparse
import json
import sys

from src.readiness.platform import ReadinessPlatform


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--environment", default="production")
    parser.add_argument("--report", default="summary")
    args = parser.parse_args()
    platform = ReadinessPlatform()
    print(json.dumps(platform.report(args.report, args.environment),
                     ensure_ascii=False, indent=2))
    return 0 if platform.gate(args.environment).get("allowed") else 2


if __name__ == "__main__":
    sys.exit(main())
