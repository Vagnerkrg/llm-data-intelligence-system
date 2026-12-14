#!/usr/bin/env python3
"""Relatório da automação de deployment. Exit 2 sem dados (honesto)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.deployment_automation import DeploymentAutomation
from src.deployment_automation.reports import render_status

def main() -> int:
    status = DeploymentAutomation().status()
    print(render_status(status))
    return 0 if status.get("status") == "ok" else 2

if __name__ == "__main__":
    raise SystemExit(main())
