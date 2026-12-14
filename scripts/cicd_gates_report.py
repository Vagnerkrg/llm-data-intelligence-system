#!/usr/bin/env python3
"""Validate declared CI/CD gates (issue #123).

Usage: cicd_gates_report.py [spec.json] [workflow.yml]
No files -> "insufficient data". Exit 0 only when verdict is ready;
2 otherwise. The workflow file is read as text for inventory only;
nothing is executed or edited.
"""
import json
import sys

sys.path.insert(0, ".")
from src.cicd_gates.platform import CicdGatesPlatform


def main(argv):
    payload = {}
    if len(argv) > 1:
        with open(argv[1], encoding="utf-8") as fh:
            payload["spec"] = json.load(fh)
    if len(argv) > 2:
        with open(argv[2], encoding="utf-8") as fh:
            payload["workflow_text"] = fh.read()
    result = CicdGatesPlatform().validate(payload)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["verdict"] == "ready" else 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
