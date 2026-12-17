#!/usr/bin/env python3
"""UI Integration report CLI (#112). Exit 0 only ready."""
from __future__ import annotations
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.ui_integration.config import UiIntegrationConfig
from src.ui_integration.platform import UiIntegrationPlatform
from src.ui_integration.reports import summary_report
def main():
    report=summary_report(UiIntegrationPlatform(UiIntegrationConfig.from_env()));print(json.dumps(report,ensure_ascii=False,indent=2));return 0 if report["gate"]["ready"] else 2
if __name__=="__main__":raise SystemExit(main())
