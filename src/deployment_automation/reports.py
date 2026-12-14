"""Relatórios legíveis a partir do status (sem números inventados)."""
from __future__ import annotations
def render_status(status: dict) -> str:
    if status.get("status") == "insufficient data":
        return "Deployment automation: insufficient data (no deployments recorded)."
    lines = [f"Deployments recorded: {status['deployments']}"]
    for state, count in sorted(status.get("by_state", {}).items()):
        lines.append(f"- {state}: {count}")
    lines.append(f"Cost (local): ${status.get('cost_usd', 0.0):.2f}")
    return "\n".join(lines)
