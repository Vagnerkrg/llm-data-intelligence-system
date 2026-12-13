"""Installed-version updates and local data migration (issue #210).

Stdlib/provider-neutral model: an update is planned as ordered,
idempotent migration steps between semantic versions. The local
client database (persistent, with continuous learning) is migrated
in place and never discarded; the ephemeral session cache is not
migrated -- it is cleared, per the approved data architecture.
A backup checkpoint is required before any data migration, and a
failed step stops the plan so it can resume or roll back.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")

UPDATE_STATES = ("planned", "backed_up", "migrating", "done", "failed", "rolled_back")


def parse_version(value: str) -> tuple[int, int, int]:
    match = _VERSION_RE.match((value or "").strip())
    if not match:
        raise ValueError("invalid_version")
    return tuple(int(part) for part in match.groups())


@dataclass(frozen=True)
class MigrationStep:
    """One ordered, idempotent local-data migration."""

    name: str
    from_version: str
    to_version: str
    touches_local_database: bool = True

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("migration_name_required")
        if parse_version(self.to_version) <= parse_version(self.from_version):
            raise ValueError("migration_must_advance_version")


@dataclass
class UpdatePlan:
    """Plan to move an installed on-premise copy to a newer version."""

    current_version: str
    target_version: str
    steps: tuple[MigrationStep, ...] = ()
    state: str = "planned"
    backup_checkpoint: str | None = None
    completed_steps: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if parse_version(self.target_version) <= parse_version(self.current_version):
            raise ValueError("target_must_be_newer")
        previous = self.current_version
        for step in self.steps:
            if step.from_version != previous:
                raise ValueError("migration_chain_gap")
            previous = step.to_version
        if self.steps and previous != self.target_version:
            raise ValueError("migration_chain_must_reach_target")
        if self.state not in UPDATE_STATES:
            raise ValueError("unknown_update_state")

    @property
    def needs_backup(self) -> bool:
        return any(step.touches_local_database for step in self.steps)

    @property
    def session_cache_action(self) -> str:
        # Ephemeral session cache is cleared on update, never migrated.
        return "clear"

    def record_backup(self, checkpoint: str) -> None:
        if not checkpoint.strip():
            raise ValueError("backup_checkpoint_required")
        self.backup_checkpoint = checkpoint.strip()
        if self.state == "planned":
            self.state = "backed_up"

    def apply_next(self, runner) -> str | None:
        """Apply the next pending step through ``runner(step)``.

        Returns the applied step name, or None when finished. A
        failure marks the plan failed and stops; completed steps are
        kept so the update can resume without re-running them.
        """
        if self.state in ("done", "rolled_back"):
            return None
        if self.needs_backup and not self.backup_checkpoint:
            raise ValueError("backup_required_before_migration")
        pending = [s for s in self.steps if s.name not in self.completed_steps]
        if not pending:
            self.state = "done"
            return None
        step = pending[0]
        self.state = "migrating"
        try:
            runner(step)
        except Exception:
            self.state = "failed"
            raise
        self.completed_steps.append(step.name)
        if len(self.completed_steps) == len(self.steps):
            self.state = "done"
        return step.name

    def rollback(self) -> None:
        if not self.backup_checkpoint:
            raise ValueError("rollback_requires_backup")
        self.state = "rolled_back"
        self.completed_steps = []


def plan_update(current: str, target: str, available: tuple[MigrationStep, ...]) -> UpdatePlan:
    """Select the ordered chain of migrations from current to target."""
    parse_version(current)
    parse_version(target)
    chain: list[MigrationStep] = []
    cursor = current
    while cursor != target:
        nxt = [s for s in available if s.from_version == cursor]
        if not nxt:
            raise ValueError("no_migration_path")
        step = min(nxt, key=lambda s: parse_version(s.to_version))
        if parse_version(step.to_version) > parse_version(target):
            raise ValueError("no_migration_path")
        chain.append(step)
        cursor = step.to_version
    return UpdatePlan(current_version=current, target_version=target, steps=tuple(chain))
