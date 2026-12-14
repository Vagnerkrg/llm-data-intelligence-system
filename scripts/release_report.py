#!/usr/bin/env python3
"""Print the V1.32 release gate verdict (issue #164).

Exit code 0 only when the status is READY; 2 otherwise, so CI can
use it as a gate without parsing output. Without evidence the
honest verdict is NOT READY / insufficient data.
"""
from __future__ import annotations

import argparse
import json
import sys

from src.release.platform import ReleasePlatform


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", default="summary")
    args = parser.parse_args()
    platform = ReleasePlatform()
    if args.report == "notes":
        print(platform.release_notes())
    else:
        print(json.dumps(platform.report(args.report),
                         ensure_ascii=False, indent=2))
    return 0 if platform.gate().get("allowed") else 2


if __name__ == "__main__":
    sys.exit(main())
