"""Telemetry policy reports."""
from __future__ import annotations


def build_report(kind: str, assessment: dict) -> dict:
    sections = assessment.get("sections", {})
    if kind == "summary":
        return {"kind": kind, "verdict": assessment.get("verdict"),
                "section_status": {n: s.get("status")
                                   for n, s in sections.items()}}
    if kind in sections:
        return {"kind": kind, **sections[kind]}
    return {"kind": kind, "status": "insufficient data",
            "detail": f"unknown report kind: {kind}"}
