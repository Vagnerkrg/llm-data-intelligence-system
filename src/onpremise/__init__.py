"""On-premise installable core (Fase 4, issues #208-#210)."""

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
from src.onpremise.updates import (
    UPDATE_STATES,
    MigrationStep,
    UpdatePlan,
    parse_version,
    plan_update,
)
__all__ = [
    "CORE_SERVICES",
    "LICENSE_STATES",
    "UPDATE_STATES",
    "REQUIRED_SECRET_NAMES",
    "Activation",
    "DataArchitecture",
    "MachineLicense",
    "MigrationStep",
    "UpdatePlan",
    "OnPremisePackage",
    "compose_services",
    "fingerprint_machine",
    "install_checklist",
    "parse_version",
    "plan_update",
]
