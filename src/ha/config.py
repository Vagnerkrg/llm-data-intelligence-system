"""HA configuration from environment (LLM_HA_*), stdlib only."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field


def _parse_json_list(raw: str) -> list:
    try:
        value = json.loads(raw) if raw.strip() else []
    except (ValueError, TypeError):
        return []
    return value if isinstance(value, list) else []


@dataclass
class HAConfig:
    environment: str = "development"
    data_dir: str = "data/ha"
    # Declared topology: [{"name": "api", "replicas": [{"id": "api-1",
    # "zone": "zone-a", "healthy": true}, ...]}, ...]
    services: list = field(default_factory=list)
    min_replicas: int = 2
    min_zones: int = 2
    # Availability target as a fraction (e.g. 0.999). None = not declared.
    availability_target: float | None = None

    @classmethod
    def from_env(cls) -> "HAConfig":
        target_raw = os.environ.get("LLM_HA_AVAILABILITY_TARGET", "").strip()
        try:
            target = float(target_raw) if target_raw else None
        except ValueError:
            target = None
        if target is not None and not 0.0 < target < 1.0:
            target = None
        return cls(
            environment=os.environ.get("LLM_HA_ENVIRONMENT", "development"),
            data_dir=os.environ.get("LLM_HA_DATA_DIR", "data/ha"),
            services=_parse_json_list(os.environ.get("LLM_HA_SERVICES", "")),
            min_replicas=max(1, int(os.environ.get("LLM_HA_MIN_REPLICAS", "2") or 2)),
            min_zones=max(1, int(os.environ.get("LLM_HA_MIN_ZONES", "2") or 2)),
            availability_target=target,
        )
