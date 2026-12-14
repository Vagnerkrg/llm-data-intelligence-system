"""Internal API version parsing and compatibility (declared only)."""
from __future__ import annotations


def parse_version(raw) -> tuple[int, int, int] | None:
    if not isinstance(raw, str):
        return None
    parts = raw.strip().lstrip("v").split(".")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return None
    return tuple(int(p) for p in parts)  # type: ignore[return-value]


def is_compatible(provider_version, consumer_requires) -> dict:
    """Same major and provider minor >= required minor = compatible."""
    provider = parse_version(provider_version)
    required = parse_version(consumer_requires)
    if provider is None or required is None:
        return {"status": "insufficient data",
                "reason": "version not declared or invalid"}
    if provider[0] != required[0]:
        return {"status": "incompatible",
                "reason": "major version differs (breaking)"}
    if provider[1] < required[1]:
        return {"status": "incompatible",
                "reason": "provider minor below consumer requirement"}
    return {"status": "compatible", "reason": "same major, minor ok"}


def deprecation_status(version, deprecated_since, sunset,
                       today: str | None = None) -> dict:
    """Deprecation only from declared dates; never invents a window."""
    if not deprecated_since:
        return {"status": "active", "version": version}
    if sunset and today and today >= sunset:
        return {"status": "sunset", "version": version,
                "deprecated_since": deprecated_since, "sunset": sunset}
    return {"status": "deprecated", "version": version,
            "deprecated_since": deprecated_since, "sunset": sunset}
