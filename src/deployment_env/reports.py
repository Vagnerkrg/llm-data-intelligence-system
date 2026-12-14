def build_report(kind,platform):
    d=platform.dashboard()
    if kind=="summary": return d
    if kind=="environments": return {"environments":d["environments"],"cost":0.0}
    raise ValueError(f"unknown report kind: {kind}")
