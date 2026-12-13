"""FinOps records (V1.32 #162).

``amount=None`` means the cost was not declared/measured; such
records are counted but never summed into a fabricated total.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone

from src.finops.config import CATEGORIES, ENVIRONMENTS, RESOURCE_TYPES


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class CostRecord:
    environment: str = "development"
    service: str = "api"
    category: str = "compute"
    amount: float | None = None  # declared cost; None = not declared
    quantity: float | None = None
    unit: str = ""
    owner: str = ""
    execution_id: str = ""
    deployment_id: str = ""
    tokens: float | None = None
    jobs: float | None = None
    successful_executions: float | None = None
    timestamp: str = ""

    def __post_init__(self):
        if self.environment not in ENVIRONMENTS:
            raise ValueError(f"unknown environment: {self.environment}")
        if self.category not in CATEGORIES:
            raise ValueError(f"unknown category: {self.category}")
        if self.amount is not None and self.amount < 0:
            raise ValueError("amount must be >= 0")
        if not self.timestamp:
            self.timestamp = _now()

    @property
    def day(self) -> str:
        return self.timestamp[:10]

    @property
    def month(self) -> str:
        return self.timestamp[:7]

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "CostRecord":
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in known})


@dataclass
class ResourceRecord:
    resource_id: str
    resource_type: str = "instance"
    environment: str = "development"
    owner: str = ""
    last_used_days_ago: float | None = None
    utilization_percent: float | None = None
    expires_in_days: float | None = None
    protected: bool = False
    timestamp: str = ""

    def __post_init__(self):
        if self.resource_type not in RESOURCE_TYPES:
            raise ValueError(f"unknown resource type: {self.resource_type}")
        if self.environment not in ENVIRONMENTS:
            raise ValueError(f"unknown environment: {self.environment}")
        # Production is protected by default: cleanup there is
        # never automatic, whatever the caller asked for.
        if self.environment == "production":
            self.protected = True
        if not self.timestamp:
            self.timestamp = _now()

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "ResourceRecord":
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in known})
