import os
from dataclasses import dataclass
@dataclass(frozen=True)
class CloudArchitectureConfig:
    store_path: str = "data/cloud_architecture.jsonl"
    min_strategy_coverage: float = 1.0
    @classmethod
    def from_env(cls):
        return cls(store_path=os.getenv("LLM_CLOUD_ARCH_STORE","data/cloud_architecture.jsonl"))
