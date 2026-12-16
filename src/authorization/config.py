"""Configuration for the authorization baseline (issue #93).

Stdlib only, provider-neutral, local cost 0.0. No credential value is ever
read here; authorization consumes an already-authenticated principal.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

RESOURCE_FAMILIES = (
    "execution", "trace", "memory", "knowledge", "learning", "evolution",
)
ACTIONS = ("read", "execute", "admin")
DISCLAIMER = (
    "Declared authorization baseline: a ready gate means policies were "
    "declared and reviewed; it does not prove every runtime endpoint is "
    "wired through AuthorizationService until integration tests pass."
)


@dataclass(frozen=True)
class AuthorizationConfig:
    store_path: str = ""
    require_second_person_approval: bool = True
    max_policy_age_days: int = 180

    @classmethod
    def from_env(cls) -> "AuthorizationConfig":
        return cls(
            store_path=os.environ.get("LLM_AUTHORIZATION_STORE", ""),
            require_second_person_approval=os.environ.get(
                "LLM_AUTHORIZATION_SECOND_PERSON", "true").lower() != "false",
            max_policy_age_days=int(os.environ.get(
                "LLM_AUTHORIZATION_MAX_POLICY_AGE_DAYS", "180")),
        )
