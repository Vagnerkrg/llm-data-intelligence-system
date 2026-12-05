"""Artifact promotion between environments.

V1.32 — Cloud & Deployment (ADR-019-003, issue #154).

The promotion rule of the whole pipeline is one sentence: **the same
artifact is promoted between environments, never rebuilt**. A build
produces one immutable image tagged with the commit SHA; development,
testing, staging and production all run that exact tag. Rebuilding
per environment would mean testing one thing and shipping another.

Design rules:

- Pure data in, pure data out: :class:`PromotionLog` is an in-memory
  record with JSON persistence. No Docker, no cluster, no provider
  SDK — the deployment script (`scripts/deploy.py`) is the only place
  that touches the outside world.
- Fail-closed promotion: promoting an artifact to an environment
  requires that artifact to be the current one in the previous
  environment of the chain (development → testing → staging →
  production). Skipping a stage, or promoting a different artifact,
  raises instead of silently deploying untested code.
- Rollback restores the previous promotion, never a rebuild: the
  previous artifact is still tagged and still in the registry, so
  rollback is a promotion of the old tag, recorded as such.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

# Promotion chain: an artifact only reaches production by passing
# through every stage in order.
PROMOTION_CHAIN = ("development", "testing", "staging", "production")

ENVIRONMENT_DEVELOPMENT = "development"
ENVIRONMENT_TESTING = "testing"
ENVIRONMENT_STAGING = "staging"
ENVIRONMENT_PRODUCTION = "production"

ENVIRONMENTS = PROMOTION_CHAIN

# A commit SHA tag: 7-40 lowercase hex characters (the full SHA or its
# common 7-character abbreviation). Anything else is not a promotable
# artifact — `:latest` and hand-written tags are rejected.
_SHA_TAG_RE = re.compile(r"^[0-9a-f]{7,40}$")


@dataclass(frozen=True)
class Artifact:
    """One immutable build artifact: an image at a commit-SHA tag."""

    image: str
    tag: str
    commit_sha: str = ""
    built_at: str = ""

    def __post_init__(self) -> None:
        if not _SHA_TAG_RE.match(self.tag):
            raise ValueError(
                f"artifact tag must be a commit SHA (7-40 hex chars), "
                f"got {self.tag!r} — tags like 'latest' are not promotable"
            )

    @property
    def reference(self) -> str:
        return f"{self.image}:{self.tag}"

    def to_dict(self) -> dict[str, object]:
        return {
            "image": self.image,
            "tag": self.tag,
            "commit_sha": self.commit_sha,
            "built_at": self.built_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Artifact":
        return cls(
            image=str(data["image"]),
            tag=str(data["tag"]),
            commit_sha=str(data.get("commit_sha", "")),
            built_at=str(data.get("built_at", "")),
        )


@dataclass(frozen=True)
class Promotion:
    """One recorded promotion of an artifact into an environment."""

    environment: str
    artifact: Artifact
    actor: str
    timestamp: str
    status: str = "promoted"

    def to_dict(self) -> dict[str, object]:
        return {
            "environment": self.environment,
            "artifact": self.artifact.to_dict(),
            "actor": self.actor,
            "timestamp": self.timestamp,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Promotion":
        return cls(
            environment=str(data["environment"]),
            artifact=Artifact.from_dict(data["artifact"]),
            actor=str(data["actor"]),
            timestamp=str(data["timestamp"]),
            status=str(data.get("status", "promoted")),
        )


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class PromotionLog:
    """Ordered record of promotions, one current artifact per env."""

    promotions: list[Promotion] = field(default_factory=list)

    def current(self, environment: str) -> Promotion | None:
        """The latest promotion recorded for an environment, if any."""
        for promotion in reversed(self.promotions):
            if promotion.environment == environment:
                return promotion
        return None

    def history(self, environment: str) -> list[Promotion]:
        return [
            p for p in self.promotions if p.environment == environment
        ]

    def promote(
        self,
        artifact: Artifact,
        to_environment: str,
        actor: str,
        *,
        timestamp: str | None = None,
    ) -> Promotion:
        """Promote ``artifact`` into ``to_environment``.

        The artifact must be the current one in the previous stage of
        the chain (development is the entry point and needs no prior
        stage). Anything else raises :class:`ValueError` — the
        promotion is refused, not recorded.
        """
        if to_environment not in ENVIRONMENTS:
            raise ValueError(f"unknown environment {to_environment!r}")
        index = PROMOTION_CHAIN.index(to_environment)
        if index > 0:
            previous_env = PROMOTION_CHAIN[index - 1]
            previous = self.current(previous_env)
            if previous is None:
                raise ValueError(
                    f"cannot promote to {to_environment}: no promotion "
                    f"recorded in {previous_env} yet"
                )
            if previous.artifact != artifact:
                raise ValueError(
                    f"cannot promote {artifact.reference} to "
                    f"{to_environment}: {previous_env} currently runs "
                    f"{previous.artifact.reference} — the same artifact "
                    f"must be promoted, never a different one"
                )
        promotion = Promotion(
            environment=to_environment,
            artifact=artifact,
            actor=actor,
            timestamp=timestamp or _now_iso(),
        )
        self.promotions.append(promotion)
        return promotion

    def rollback(
        self,
        environment: str,
        actor: str,
        *,
        timestamp: str | None = None,
    ) -> Promotion:
        """Roll back ``environment`` to its previous artifact.

        Returns the new promotion (status ``rolled-back``) that records
        the previous artifact as current again. Raises
        :class:`ValueError` when there is nothing to roll back to.
        """
        past = self.history(environment)
        if len(past) < 2:
            raise ValueError(
                f"cannot roll back {environment}: no previous "
                f"promotion recorded"
            )
        previous = past[-2]
        promotion = Promotion(
            environment=environment,
            artifact=previous.artifact,
            actor=actor,
            timestamp=timestamp or _now_iso(),
            status="rolled-back",
        )
        self.promotions.append(promotion)
        return promotion

    def to_dict(self) -> dict[str, object]:
        return {"promotions": [p.to_dict() for p in self.promotions]}

    def save(self, path: str | Path) -> None:
        Path(path).write_text(
            json.dumps(self.to_dict(), indent=2), encoding="utf-8"
        )

    @classmethod
    def load(cls, path: str | Path) -> "PromotionLog":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(
            promotions=[
                Promotion.from_dict(item)
                for item in data.get("promotions", [])
            ]
        )
