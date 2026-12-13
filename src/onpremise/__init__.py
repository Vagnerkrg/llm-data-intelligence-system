"""On-premise installable core (Fase 4, issues #208-#209)."""

from src.onpremise.licensing import (
    LICENSE_STATES,
    Activation,
    MachineLicense,
    fingerprint_machine,
)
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
    "LICENSE_STATES",
    "REQUIRED_SECRET_NAMES",
    "Activation",
    "DataArchitecture",
    "MachineLicense",
    "OnPremisePackage",
    "compose_services",
    "fingerprint_machine",
    "install_checklist",
]
