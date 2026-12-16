from .models import CATEGORIES

def build_report(kind, platform):
    ev = platform.evaluate()
    if kind == "summary":
        return {"kind": kind, **ev}
    if kind == "catalog":
        return {"kind": kind, "catalog": {k: list(v) for k, v in CATEGORIES.items()},
                "status": ev["status"], "disclaimer": ev["disclaimer"]}
    if kind == "gaps":
        return {"kind": kind, "status": ev["status"], "blockers": ev["blockers"],
                "disclaimer": ev["disclaimer"]}
    raise ValueError(f"unknown report kind: {kind}")
