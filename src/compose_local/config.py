"""Policy knobs for local Compose validation (issue #122)."""
from __future__ import annotations
import os
from dataclasses import dataclass
RESTART_POLICIES=("no","always","on-failure","unless-stopped")
SECRET_NAME_HINTS=("KEY","TOKEN","SECRET","PASSWORD","PASSWD","CREDENTIAL")
@dataclass(frozen=True)
class ComposeConfig:
    store_path:str="data/compose_local_audit.jsonl"
    # Only these host ports may be published by default (declared, local).
    max_published_ports:int=4
    require_healthcheck:bool=True
    def __post_init__(self):
        if self.max_published_ports<0: raise ValueError("max_published_ports must be >= 0")
    @classmethod
    def from_env(cls):
        return cls(store_path=os.getenv("LLM_COMPOSE_STORE_PATH",cls.store_path),
          max_published_ports=int(os.getenv("LLM_COMPOSE_MAX_PUBLISHED_PORTS",cls.max_published_ports)),
          require_healthcheck=os.getenv("LLM_COMPOSE_REQUIRE_HEALTHCHECK","true").lower() not in ("0","false","no"))
