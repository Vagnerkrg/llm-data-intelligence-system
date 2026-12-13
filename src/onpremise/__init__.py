"""On-premise installable core (Fase 4, issues #208-#211)."""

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
from src.onpremise.validation import (
    REQUIRED_CHECKS,
    VALIDATION_ENVIRONMENTS,
    ValidationRun,
    validation_gate,
)

__all__ = [
    "Activation",
    "CORE_SERVICES",
    "DataArchitecture",
    "LICENSE_STATES",
    "MachineLicense",
    "MigrationStep",
    "OnPremisePackage",
    "REQUIRED_CHECKS",
    "REQUIRED_SECRET_NAMES",
    "UPDATE_STATES",
    "UpdatePlan",
    "VALIDATION_ENVIRONMENTS",
    "ValidationRun",
    "compose_services",
    "fingerprint_machine",
    "install_checklist",
    "parse_version",
    "plan_update",
    "validation_gate",
]
