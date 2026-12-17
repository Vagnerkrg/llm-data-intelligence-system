#!/usr/bin/env python3
"""UI States report CLI (#111). Exit 0 only ready."""
from __future__ import annotations
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.ui_states.config import UiStatesConfig
from src.ui_states.platform import UiStatesPlatform
from src.ui_states.reports import summary_report
def main():
    report=summary_report(UiStatesPlatform(UiStatesConfig.from_env()));print(json.dumps(report,ensure_ascii=False,indent=2));return 0 if report["gate"]["ready"] else 2
if __name__=="__main__":raise SystemExit(main())
