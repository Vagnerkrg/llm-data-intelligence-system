"""On-premise installable core (Fase 4, issue #208)."""

from src.onpremise.package import (
    CORE_SERVICES,
    REQUIRED_SECRET_NAMES,
    DataArchitecture,
    OnPremisePackage,
    compose_services,
    install_checklist,
)

__all__ = [
    "CORE_SERVICES",
    "REQUIRED_SECRET_NAMES",
    "DataArchitecture",
    "OnPremisePackage",
    "compose_services",
    "install_checklist",
]
