#!/usr/bin/env python3
"""Relatório do baseline de backup. Exit 0 só se ready; 2 caso contrário."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.backup_baseline import BackupBaselinePlatform
from src.backup_baseline.reports import build_report, render_summary

def main() -> int:
    report = build_report("summary", BackupBaselinePlatform())
    print(render_summary(report))
    return 0 if report["baseline_ready"] else 2

if __name__ == "__main__":
    raise SystemExit(main())
