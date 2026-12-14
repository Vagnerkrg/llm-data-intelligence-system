"""Configuração do Backup/Recovery Baseline (issue #128). Stdlib, custo 0."""
from __future__ import annotations
import os
from dataclasses import dataclass

# Classes de dado/artefato nomeadas na issue #128.
DATA_CLASSES = ("database", "execution_history", "memory", "knowledge",
                "cognitive_evaluation", "learning_data", "evolution_data",
                "observability_data", "configuration", "models",
                "generated_artifacts", "deployment_metadata")
TIERS = ("critical", "recoverable", "temporary")
STORAGE_KINDS = ("local", "object_storage", "file_share", "database_native",
                 "artifact_registry", "other_declared")

@dataclass(frozen=True)
class BackupBaselineConfig:
    enabled: bool = True
    restore_test_max_age_days: int = 90
    backup_stale_factor: float = 2.0  # idade > frequência * fator = stale
    store_path: str = "data/backup-baseline/baseline.jsonl"
    cost_usd: float = 0.0

    @classmethod
    def from_env(cls) -> "BackupBaselineConfig":
        def b(name, default):
            v = os.getenv(name)
            return default if v is None else v.strip().lower() in ("1", "true", "yes", "on")
        return cls(
            enabled=b("LLM_BACKUP_BASELINE_ENABLED", True),
            restore_test_max_age_days=max(1, int(os.getenv(
                "LLM_BACKUP_BASELINE_RESTORE_TEST_MAX_AGE_DAYS", "90"))),
            backup_stale_factor=max(1.0, float(os.getenv(
                "LLM_BACKUP_BASELINE_STALE_FACTOR", "2.0"))),
            store_path=os.getenv("LLM_BACKUP_BASELINE_STORE", cls.store_path),
        )
