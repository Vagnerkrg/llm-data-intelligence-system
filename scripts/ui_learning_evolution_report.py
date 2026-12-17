#!/usr/bin/env python3
"""Learning & Evolution Views report CLI (#109). Exit 0 only ready."""
from __future__ import annotations
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.ui_learning_evolution.config import UiLearningEvolutionConfig
from src.ui_learning_evolution.platform import UiLearningEvolutionPlatform
from src.ui_learning_evolution.reports import summary_report
def main():
    report=summary_report(UiLearningEvolutionPlatform(UiLearningEvolutionConfig.from_env()));print(json.dumps(report,ensure_ascii=False,indent=2));return 0 if report["gate"]["ready"] else 2
if __name__=="__main__":raise SystemExit(main())
