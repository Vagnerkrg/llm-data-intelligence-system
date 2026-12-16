"""Print the input-security limits summary as JSON (issue #94)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.input_security.reports import summary_report  # noqa: E402

if __name__ == "__main__":
    print(json.dumps(summary_report(), indent=2, sort_keys=True))
