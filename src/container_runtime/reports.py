def render_summary(summary,gate):
    lines=["# Container runtime contract","",
           f"- status: {summary.get('status')}","- validations: "+str(summary.get("validations",0)),
           f"- last verdict: {summary.get('last_verdict','insufficient data')}",
           f"- gate: {gate.get('gate')} ({gate.get('reason')})","- cost: 0.0 (local, provider-neutral)"]
    return "\n".join(lines)+"\n"
