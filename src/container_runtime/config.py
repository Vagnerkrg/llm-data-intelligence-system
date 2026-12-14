import os
from dataclasses import dataclass
@dataclass(frozen=True)
class ContainerRuntimeConfig:
    store_path: str = "data/container_runtime.jsonl"
    max_memory_mb: int = 8192
    max_cpus: float = 4.0
    max_pids: int = 512
    min_stop_grace_seconds: int = 10
    max_health_interval_seconds: int = 60
    @classmethod
    def from_env(cls):
        return cls(store_path=os.getenv("LLM_CONTAINER_RUNTIME_STORE","data/container_runtime.jsonl"))
