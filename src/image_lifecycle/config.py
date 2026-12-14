"""Policy knobs (issue #124). Provider-neutral: no registry is
contacted, no credential is read, nothing is pushed or deleted.
Vulnerability counts and scan results are only ever *declared* by
whoever ran a scanner; absent declaration means unknown, never zero.
"""
from __future__ import annotations
import os
from dataclasses import dataclass

ENVIRONMENTS=("development","testing","staging","production")
STRICT_ENVIRONMENTS=("staging","production")
MUTABLE_TAGS=("latest","dev","development","staging","main","edge","nightly")
SECRET_FIELD_HINTS=("secret_value","password","passwd","token_value",
                    "api_key_value","credential_value","registry_password")

@dataclass(frozen=True)
class ImageLifecycleConfig:
    store_path: str="data/image_lifecycle_audit.jsonl"
    # Retention: declared age beyond these days becomes a cleanup
    # *candidate* (plan only). Production/release images are protected.
    retention_days_development: int=14
    retention_days_staging: int=30
    retention_days_production: int=180
    min_keep_per_repository: int=3
    # Declared vulnerability ceilings for publish/promotion gates.
    max_critical_vulnerabilities: int=0
    max_high_vulnerabilities: int=0
    scan_max_age_days: int=30
    require_digest_in_production: bool=True
    require_provenance_in_production: bool=True

    def __post_init__(self):
        for name in ("retention_days_development","retention_days_staging",
                     "retention_days_production","min_keep_per_repository",
                     "scan_max_age_days"):
            if getattr(self,name)<0: raise ValueError(f"{name} must be >= 0")
        if self.min_keep_per_repository<1:
            raise ValueError("min_keep_per_repository must be >= 1")

    def retention_days(self,environment):
        return {"development":self.retention_days_development,
                "testing":self.retention_days_development,
                "staging":self.retention_days_staging,
                "production":self.retention_days_production}[environment]

    @classmethod
    def from_env(cls):
        def i(name,default): return int(os.getenv(name,default))
        def b(name,default):
            return os.getenv(name,str(default)).lower() in ("1","true","yes")
        return cls(
            store_path=os.getenv("LLM_IMAGE_STORE_PATH",cls.store_path),
            retention_days_development=i("LLM_IMAGE_RETENTION_DAYS_DEVELOPMENT",cls.retention_days_development),
            retention_days_staging=i("LLM_IMAGE_RETENTION_DAYS_STAGING",cls.retention_days_staging),
            retention_days_production=i("LLM_IMAGE_RETENTION_DAYS_PRODUCTION",cls.retention_days_production),
            min_keep_per_repository=i("LLM_IMAGE_MIN_KEEP_PER_REPOSITORY",cls.min_keep_per_repository),
            max_critical_vulnerabilities=i("LLM_IMAGE_MAX_CRITICAL_VULNERABILITIES",cls.max_critical_vulnerabilities),
            max_high_vulnerabilities=i("LLM_IMAGE_MAX_HIGH_VULNERABILITIES",cls.max_high_vulnerabilities),
            scan_max_age_days=i("LLM_IMAGE_SCAN_MAX_AGE_DAYS",cls.scan_max_age_days),
            require_digest_in_production=b("LLM_IMAGE_REQUIRE_DIGEST_IN_PRODUCTION",True),
            require_provenance_in_production=b("LLM_IMAGE_REQUIRE_PROVENANCE_IN_PRODUCTION",True),
        )
