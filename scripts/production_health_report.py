#!/usr/bin/env python3
"""Relatório de Production Health. Exit 0 só se ready; 2 caso contrário."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.production_health import ProductionHealthPlatform
from src.production_health.reports import build_report, render_summary

def main() -> int:
    report = build_report("summary", ProductionHealthPlatform())
    print(render_summary(report))
    return 0 if report["ready"] else 2

if __name__ == "__main__":
    raise SystemExit(main())
