from dataclasses import dataclass
@dataclass(frozen=True)
class DeploymentEnvConfig:
    store_path: str = "data/deployment_env.jsonl"
    max_replicas: int = 20
    require_digest_in_strict: bool = True
