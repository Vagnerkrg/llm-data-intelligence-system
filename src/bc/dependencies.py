"""Critical dependency mapping: what breaks when a dependency fails."""
from __future__ import annotations


def map_dependencies(dependencies: list[dict]) -> dict:
    """Build the dependency graph and flag single points of failure.

    Each entry: {name, kind (internal|external), functions: [...],
    fallback (optional description)}. A dependency serving a function
    with no declared fallback is a single point of failure for it.
    """
    if not dependencies:
        return {"status": "insufficient data", "dependencies": [],
                "single_points_of_failure": [],
                "reason": "no dependencies declared"}
    graph, spof = [], []
    for dep in dependencies:
        functions = list(dep.get("functions") or [])
        fallback = dep.get("fallback") or None
        entry = {"name": dep.get("name", "unnamed"),
                 "kind": dep.get("kind", "internal"),
                 "functions": functions, "fallback": fallback,
                 "single_point_of_failure": bool(functions) and not fallback}
        graph.append(entry)
        if entry["single_point_of_failure"]:
            spof.append({"dependency": entry["name"],
                         "functions_at_risk": functions})
    return {"status": "ok", "dependencies": graph,
            "single_points_of_failure": spof}


def affected_functions(dependencies: list[dict], failed: str) -> dict:
    """Which functions lose service if `failed` goes down."""
    for dep in dependencies:
        if dep.get("name") == failed:
            return {"dependency": failed,
                    "functions_affected": list(dep.get("functions") or []),
                    "fallback": dep.get("fallback") or None,
                    "mitigated": bool(dep.get("fallback"))}
    return {"dependency": failed, "status": "insufficient data",
            "reason": "dependency not declared"}
