"""Data-type taxonomy and architecture validation (issue #134).

Each data type carries an expected persistence profile. Declared
profiles are validated against the taxonomy rules; nothing here
connects to storage or moves data.
"""
from __future__ import annotations

# Expected architecture per data type. "consistency" lists the
# acceptable declared models; "backup" is required for critical
# persistent data; cache/ephemeral is never a source of truth.
TAXONOMY = {
    "transactional": {
        "durability": "persistent", "critical": True,
        "consistency": ["strong"],
        "partitioning": ["hash", "range", "tenant", "none"],
        "append_only": False,
    },
    "execution_history": {
        "durability": "persistent", "critical": True,
        "consistency": ["strong", "read_your_writes"],
        "partitioning": ["time", "tenant", "hash"],
        "append_only": True,
    },
    "cognitive_memory": {
        "durability": "persistent", "critical": True,
        "consistency": ["strong", "read_your_writes"],
        "partitioning": ["tenant", "hash", "none"],
        "append_only": False,
    },
    "cognitive_knowledge": {
        "durability": "persistent", "critical": True,
        "consistency": ["strong", "read_your_writes", "eventual"],
        "partitioning": ["hash", "tenant", "none"],
        "append_only": False,
    },
    "cognitive_evaluation": {
        "durability": "persistent", "critical": False,
        "consistency": ["strong", "read_your_writes", "eventual"],
        "partitioning": ["time", "hash", "none"],
        "append_only": True,
    },
    "cognitive_learning": {
        "durability": "persistent", "critical": False,
        "consistency": ["read_your_writes", "eventual"],
        "partitioning": ["time", "hash", "none"],
        "append_only": True,
    },
    "cognitive_evolution": {
        "durability": "persistent", "critical": False,
        "consistency": ["read_your_writes", "eventual"],
        "partitioning": ["time", "hash", "none"],
        "append_only": True,
    },
    "observability": {
        "durability": "persistent", "critical": False,
        "consistency": ["eventual", "read_your_writes"],
        "partitioning": ["time"],
        "append_only": True,
    },
    "artifacts": {
        "durability": "persistent", "critical": True,
        "consistency": ["strong", "read_your_writes"],
        "partitioning": ["hash", "tenant", "time"],
        "append_only": True,  # immutable, content-addressed
    },
    "ephemeral_cache": {
        "durability": "ephemeral", "critical": False,
        "consistency": ["eventual"],
        "partitioning": ["hash", "none"],
        "append_only": False,
    },
}

SENSITIVITIES = ["public", "internal", "confidential", "restricted"]


def validate_profile(profile: dict) -> list:
    """Return architecture violations for one declared profile."""
    violations = []
    data_type = profile.get("data_type")
    spec = TAXONOMY.get(data_type)
    if spec is None:
        return [f"unknown data_type: {data_type!r}"]
    if profile.get("durability", spec["durability"]) != spec["durability"]:
        violations.append(
            f"{data_type}: durability must be {spec['durability']}")
    consistency = profile.get("consistency")
    if consistency not in spec["consistency"]:
        violations.append(
            f"{data_type}: consistency {consistency!r} not in "
            f"{spec['consistency']}")
    critical = profile.get("critical", spec["critical"])
    if spec["critical"] and not critical:
        violations.append(f"{data_type}: must be treated as critical")
    if critical and spec["durability"] == "persistent" \
            and not profile.get("backup"):
        violations.append(
            f"{data_type}: critical persistent data requires backup")
    if data_type == "ephemeral_cache" and profile.get("source_of_truth"):
        violations.append(
            "ephemeral_cache: cache is never a source of truth")
    if spec["append_only"] and profile.get("mutable"):
        violations.append(
            f"{data_type}: append-only/immutable data must not be mutable")
    sensitivity = profile.get("sensitivity", "internal")
    if sensitivity not in SENSITIVITIES:
        violations.append(f"{data_type}: unknown sensitivity "
                          f"{sensitivity!r}")
    if sensitivity in ("confidential", "restricted") \
            and not profile.get("encryption_at_rest"):
        violations.append(
            f"{data_type}: {sensitivity} data requires "
            "encryption_at_rest declared")
    partitioning = (profile.get("partitioning") or {}).get("strategy")
    if partitioning is not None \
            and partitioning not in spec["partitioning"]:
        violations.append(
            f"{data_type}: partitioning {partitioning!r} not in "
            f"{spec['partitioning']}")
    return violations


def assess_taxonomy(profiles: list) -> dict:
    if not profiles:
        return {"status": "insufficient data", "profiles": [],
                "violations": [], "missing_data_types": sorted(TAXONOMY)}
    results, violations = [], []
    declared = set()
    for profile in profiles:
        declared.add(profile.get("data_type"))
        found = validate_profile(profile)
        violations.extend(found)
        results.append({"data_type": profile.get("data_type"),
                        "violations": found})
    return {
        "status": "violations" if violations else "ok",
        "profiles": results,
        "violations": violations,
        "missing_data_types": sorted(set(TAXONOMY) - declared),
    }
