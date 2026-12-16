#!/usr/bin/env python3
"""Print data-protection gate; exit 2 unless ready (issue #96)."""
import json
import sys

from src.data_protection.config import DataProtectionConfig
from src.data_protection.platform import DataProtectionPlatform


def main() -> int:
    platform = DataProtectionPlatform(DataProtectionConfig.from_env())
    print(json.dumps(platform.summary(), indent=2))
    return 0 if platform.gate()["ready"] else 2


if __name__ == "__main__":
    sys.exit(main())
