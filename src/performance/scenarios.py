"""Load-test scenarios (V1.32 #151).

A scenario is one named load shape: how many virtual users, for
how long, with what ramp-up, and (optionally) a target request
rate. The five built-in presets follow the performance test model
of issue #151 — normal load, peak load, stress, spike and
endurance — with deliberately small, local-safe defaults: a load
test must be runnable on a laptop or a free CI runner without
saturating the machine it measures.

Kinds (from the issue):

- ``load`` — sustained load at the expected level;
- ``stress`` — load past the expected peak, to find the breaking point;
- ``spike`` — a sudden jump from low to high load and back;
- ``endurance`` — moderate load for a long time, to find leaks;
- ``regression`` — the same shape as a baseline run, to compare;
- ``gate`` — a short run used as a deployment gate;
- ``provider`` — load against an AI provider target (latency focus);
- ``cognitive`` — load against the cognitive pipeline stages.

Custom scenarios are validated against the configuration caps:
a scenario that exceeds ``max_virtual_users`` or
``max_duration_seconds`` is rejected, never silently trimmed.
"""

from __future__ import annotations

from dataclasses import dataclass

SCENARIO_KINDS = (
    "load",
    "stress",
    "spike",
    "endurance",
    "regression",
    "gate",
    "provider",
    "cognitive",
)

# Built-in presets: (kind, virtual_users, duration_seconds,
# ramp_up_seconds, target_rps or None for "as fast as possible").
PRESETS: dict[str, tuple[str, int, int, int, float | None]] = {
    "normal": ("load", 5, 10, 2, None),
    "peak": ("load", 20, 30, 5, None),
    "stress": ("stress", 50, 30, 5, None),
    "spike": ("spike", 50, 30, 0, None),
    "endurance": ("endurance", 10, 60, 5, None),
    "gate": ("gate", 5, 10, 0, None),
}


@dataclass(frozen=True)
class Scenario:
    """One load shape."""

    name: str
    kind: str
    virtual_users: int
    duration_seconds: int
    ramp_up_seconds: int = 0
    target_rps: float | None = None
    max_iterations: int | None = None

    def validate(
        self, *, max_virtual_users: int, max_duration_seconds: int
    ) -> list[str]:
        """List every violation of this scenario (empty = valid)."""
        violations: list[str] = []
        if not self.name:
            violations.append("scenario name must not be empty")
        if self.kind not in SCENARIO_KINDS:
            violations.append(
                f"unknown scenario kind {self.kind!r}; "
                f"expected one of {', '.join(SCENARIO_KINDS)}"
            )
        if self.virtual_users < 1:
            violations.append(
                f"virtual_users must be at least 1, got {self.virtual_users}"
            )
        if self.virtual_users > max_virtual_users:
            violations.append(
                f"virtual_users {self.virtual_users} exceeds the cap "
                f"{max_virtual_users} (LLM_PERF_MAX_VIRTUAL_USERS)"
            )
        if self.duration_seconds < 1:
            violations.append(
                f"duration_seconds must be at least 1, " f"got {self.duration_seconds}"
            )
        if self.duration_seconds > max_duration_seconds:
            violations.append(
                f"duration_seconds {self.duration_seconds} exceeds the cap "
                f"{max_duration_seconds} (LLM_PERF_MAX_DURATION_SECONDS)"
            )
        if self.ramp_up_seconds < 0:
            violations.append(
                f"ramp_up_seconds must not be negative, " f"got {self.ramp_up_seconds}"
            )
        if self.ramp_up_seconds > self.duration_seconds:
            violations.append(
                f"ramp_up_seconds {self.ramp_up_seconds} exceeds "
                f"duration_seconds {self.duration_seconds}"
            )
        if self.target_rps is not None and self.target_rps <= 0:
            violations.append(f"target_rps must be positive, got {self.target_rps}")
        if self.max_iterations is not None and self.max_iterations < 1:
            violations.append(
                f"max_iterations must be at least 1, " f"got {self.max_iterations}"
            )
        return violations

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "kind": self.kind,
            "virtual_users": self.virtual_users,
            "duration_seconds": self.duration_seconds,
            "ramp_up_seconds": self.ramp_up_seconds,
            "target_rps": self.target_rps,
            "max_iterations": self.max_iterations,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "Scenario":
        """Rebuild a scenario from :meth:`to_dict` output."""
        return cls(
            name=str(data["name"]),
            kind=str(data["kind"]),
            virtual_users=int(data["virtual_users"]),  # type: ignore[arg-type]
            duration_seconds=int(data["duration_seconds"]),  # type: ignore[arg-type]
            ramp_up_seconds=int(data.get("ramp_up_seconds", 0)),  # type: ignore[arg-type]
            target_rps=(
                float(data["target_rps"])
                if data.get("target_rps") is not None
                else None
            ),
            max_iterations=(
                int(data["max_iterations"])
                if data.get("max_iterations") is not None
                else None
            ),
        )


def preset(name: str) -> Scenario:
    """Return the built-in preset ``name`` (``KeyError`` when unknown)."""
    kind, users, duration, ramp_up, target_rps = PRESETS[name]
    return Scenario(
        name=name,
        kind=kind,
        virtual_users=users,
        duration_seconds=duration,
        ramp_up_seconds=ramp_up,
        target_rps=target_rps,
    )


def preset_names() -> list[str]:
    """Names of the built-in presets, in definition order."""
    return list(PRESETS)
