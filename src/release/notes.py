"""Release notes generated from declared data only (#164).

Sections without evidence say so explicitly; the generator never
invents features, numbers or a READY status.
"""
from __future__ import annotations


def release_notes(evaluation: dict) -> str:
    lines = [f"# LLM Data Intelligence System v{evaluation['version']}",
             "",
             f"Release status: **{evaluation['status']}** "
             f"({evaluation['reason']})",
             f"Evidence coverage: {evaluation['coverage']:.0%} "
             f"(minimum {evaluation['min_coverage']:.0%})",
             "", "## V1.32 modules", ""]
    for mod in evaluation["modules"]:
        state = "passing" if mod["passing"] else "not yet evidenced"
        lines.append(f"- #{mod['issue']} {mod['name']} "
                     f"({mod['area']}, declared: {mod['declared_state']})"
                     f" — {state}")
    lines += ["", "## Known blockers", ""]
    if evaluation["open_critical_blockers"]:
        lines.append(f"- {evaluation['open_critical_blockers']} open "
                     "critical blocker(s) recorded")
    else:
        lines.append("- None recorded (absence of records is not "
                     "proof of absence)")
    lines += ["", "## Notes", "",
              "Generated from declared module states and recorded "
              "evidence only. Local/provider-neutral deployment; "
              "declared local cost 0.0.", ""]
    return "\n".join(lines)
