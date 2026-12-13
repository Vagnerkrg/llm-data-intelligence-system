"""Installable on-premise core package model (issue #208, Fase 4).

Decision (approved product plan + audit note 2026-12-13): the client
installs the core on their own machine (home or company PC) with a local
interface. Data architecture decided by Vagner: on the PC, a persistent
local database of the researched files that learns continuously about
the company; on the phone, access to the company database over the
internet; session cache/log on the server, erased when the session
closes, kept separate from the client's persistent database.

This module is the validated, stdlib/provider-neutral model of that
package: services, volumes, ports and the data-architecture invariants.
It records secret *names* only, never values, and invents no prices.
The Compose file under deploy/onpremise mirrors this model.
"""

from __future__ import annotations

from dataclasses import dataclass

# Services in the installable core. All run on the client's machine.
CORE_SERVICES = ("api", "local_interface", "local_database")

# Persistent data lives in a named volume; session cache never does.
PERSISTENT_VOLUME = "client_data"
SESSION_CACHE_VOLUME = "session_cache"

# Secret names the package expects from the client's environment.
# Names only, never values.
REQUIRED_SECRET_NAMES = ("LLM_API_KEY",)

# Local interface is bound to the machine by default; remote (phone)
# access goes through the authenticated API, never the raw database.
DEFAULT_INTERFACE_HOST = "127.0.0.1"
DEFAULT_INTERFACE_PORT = 8080


@dataclass(frozen=True)
class DataArchitecture:
    """The three data layers and their separation invariants."""

    local_database_persistent: bool = True
    local_database_learns: bool = True
    phone_access_via_internet: bool = True
    session_cache_erased_on_close: bool = True
    session_cache_separate_from_client_db: bool = True

    def violations(self) -> tuple[str, ...]:
        problems = []
        if not self.local_database_persistent:
            problems.append("local_database_must_persist")
        if not self.local_database_learns:
            problems.append("local_database_must_learn")
        if not self.phone_access_via_internet:
            problems.append("phone_access_required")
        if not self.session_cache_erased_on_close:
            problems.append("session_cache_must_be_erased")
        if not self.session_cache_separate_from_client_db:
            problems.append("session_cache_must_be_separate")
        return tuple(problems)

    @property
    def is_valid(self) -> bool:
        return not self.violations()


@dataclass(frozen=True)
class OnPremisePackage:
    """Installable core: Compose services + local interface."""

    services: tuple[str, ...] = CORE_SERVICES
    interface_host: str = DEFAULT_INTERFACE_HOST
    interface_port: int = DEFAULT_INTERFACE_PORT
    configured_secret_names: tuple[str, ...] = ()
    architecture: DataArchitecture = DataArchitecture()

    def __post_init__(self) -> None:
        unknown = [s for s in self.services if s not in CORE_SERVICES]
        if unknown:
            raise ValueError(f"unknown core services: {unknown}")
        if not (1 <= self.interface_port <= 65535):
            raise ValueError(f"invalid interface port: {self.interface_port}")

    @property
    def missing_services(self) -> tuple[str, ...]:
        return tuple(s for s in CORE_SERVICES if s not in self.services)

    @property
    def missing_secret_names(self) -> tuple[str, ...]:
        return tuple(
            name
            for name in REQUIRED_SECRET_NAMES
            if name not in self.configured_secret_names
        )

    @property
    def interface_is_local_only(self) -> bool:
        return self.interface_host in ("127.0.0.1", "localhost", "::1")

    def install_blockers(self) -> tuple[str, ...]:
        blockers = []
        if self.missing_services:
            blockers.append("missing_core_services")
        if self.missing_secret_names:
            blockers.append("missing_secret_names")
        if not self.architecture.is_valid:
            blockers.append("data_architecture_invalid")
        return tuple(blockers)

    @property
    def ready_to_install(self) -> bool:
        return not self.install_blockers()


def compose_services() -> dict[str, dict[str, object]]:
    """Compose service definitions mirroring the model (no secrets)."""
    return {
        "api": {
            "build": ".",
            "environment_names": list(REQUIRED_SECRET_NAMES),
            "volumes": [f"{PERSISTENT_VOLUME}:/data/client"],
            "depends_on": ["local_database"],
        },
        "local_interface": {
            "build": ".",
            "ports": [f"{DEFAULT_INTERFACE_HOST}:{DEFAULT_INTERFACE_PORT}:8080"],
            "depends_on": ["api"],
        },
        "local_database": {
            "volumes": [f"{PERSISTENT_VOLUME}:/data/client"],
        },
    }


def install_checklist(package: OnPremisePackage) -> tuple[str, ...]:
    """Human checklist; only lists what is actually missing."""
    items = []
    for service in package.missing_services:
        items.append(f"add_service:{service}")
    for name in package.missing_secret_names:
        items.append(f"configure_secret:{name}")
    for violation in package.architecture.violations():
        items.append(f"fix_architecture:{violation}")
    if not items:
        items.append("ready_to_install")
    return tuple(items)
