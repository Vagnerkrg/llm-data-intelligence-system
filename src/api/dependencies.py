"""Dependency providers for the API layer."""

from functools import lru_cache

from src.application.cognitive_state_service import (
    CognitiveStateApplicationService,
)
from src.application.execution_service import (
    ExecutionApplicationService,
)
from src.application.execution_trace_service import (
    ExecutionTraceApplicationService,
)
from src.application.intelligence_system import (
    IntelligenceSystem,
)
from src.application.learning_evolution_service import (
    LearningEvolutionApplicationService,
)
from src.application.memory_knowledge_service import (
    MemoryKnowledgeApplicationService,
)
from src.observability.services.platform import ObservabilityPlatform


@lru_cache
def get_observability_platform() -> ObservabilityPlatform:
    """Return the process-wide observability platform singleton.

    V1.32 (#159): the observability API reads from this facade.
    """
    return ObservabilityPlatform()


@lru_cache
def get_intelligence_system() -> IntelligenceSystem:
    """
    Return the legacy Intelligence System singleton.
    """
    return IntelligenceSystem()


@lru_cache
def get_execution_service() -> ExecutionApplicationService:
    """
    Return the Execution API application service.

    The Agent Runtime remains behind the application boundary.
    """
    return ExecutionApplicationService(
        intelligence_system=get_intelligence_system(),
    )


@lru_cache
def get_execution_trace_service() -> ExecutionTraceApplicationService:
    """
    Return the read-only Execution Trace application service.

    Trace access remains behind the application layer and does not expose
    the Observability repository directly to the API controller.
    """
    return ExecutionTraceApplicationService()


@lru_cache
def get_cognitive_state_service() -> CognitiveStateApplicationService:
    """Return the cognitive state application service."""
    return CognitiveStateApplicationService()


@lru_cache
def get_memory_knowledge_service() -> MemoryKnowledgeApplicationService:
    """Return the Memory and Knowledge application service."""
    return MemoryKnowledgeApplicationService()


@lru_cache
def get_learning_evolution_service() -> LearningEvolutionApplicationService:
    """Return the Learning and Evolution application service."""
    return LearningEvolutionApplicationService()


@lru_cache
def get_capacity_platform() -> "CapacityPlatform":
    """Return the capacity planning platform singleton (V1.32 #150)."""
    from src.capacity.config import load_capacity_config
    from src.capacity.platform import CapacityPlatform

    return CapacityPlatform(load_capacity_config())
  
@lru_cache

def get_performance_platform() -> "PerformancePlatform":
    """Return the performance engineering platform singleton.

    Built from the performance configuration (V1.32 #151). Runs
    are kept in memory; the CLI (``scripts/run_load_test.py``)
    persists them to the data directory. The platform never
    invents data it does not have.
    """
    from src.performance.config import load_performance_config
    from src.performance.platform import PerformancePlatform

    return PerformancePlatform(load_performance_config())
  
@lru_cache
  
def get_async_platform() -> "AsyncProcessingPlatform":
    """Return the async processing platform singleton.

    Built from the runtime configuration (V1.32 #158). Workers are
    created but not started — the API only enqueues and observes;
    workers run as a separate process (``scripts/run_worker.py``).
    A Redis backend that cannot be reached fails here, at first use,
    with a clear error instead of serving half-working endpoints.
    """
    from src.cache.config import CacheConfig, QueueConfig
    from src.config.runtime import load_runtime_config
    from src.queue.platform import AsyncProcessingPlatform

    runtime = load_runtime_config()
    return AsyncProcessingPlatform.from_configs(
        CacheConfig(
            backend=runtime.cache_backend,
            redis_url=runtime.redis_url,
            default_ttl_seconds=runtime.cache_default_ttl_seconds,
            max_entries=runtime.cache_max_entries,
        ),
        QueueConfig(
            backend=runtime.queue_backend,
            redis_url=runtime.redis_url,
            worker_count=runtime.worker_count,
            max_depth=runtime.queue_max_depth,
            default_max_retries=runtime.job_max_retries,
        ),
    )


@lru_cache
def get_networking_platform() -> "NetworkingPlatform":
    """Return the networking platform singleton.

    Built from the networking configuration (V1.32 #156). Local,
    provider-neutral model only: nothing provisions cloud resources,
    changes DNS/firewall rules or moves real traffic.
    """
    from src.networking.platform import NetworkingPlatform

    return NetworkingPlatform()


@lru_cache
def get_database_platform() -> "DatabasePlatform":
    """Return the database platform singleton (V1.32 #157).

    Local, provider-neutral model only: nothing provisions managed
    services, runs DDL or touches real data.
    """
    from src.database.platform import DatabasePlatform

    return DatabasePlatform()


@lru_cache
def get_autoscaling_platform() -> "AutoscalingPlatform":
    """Return the autoscaling platform singleton (V1.32 #160).

    Local, provider-neutral model only: nothing provisions
    instances, changes traffic or incurs cost.
    """
    from src.autoscaling.platform import AutoscalingPlatform

    return AutoscalingPlatform()


@lru_cache
def get_finops_platform() -> "FinOpsPlatform":
    """Return the finops platform singleton (V1.32 #162).

    Local, provider-neutral model only: budgets are declared
    values, nothing provisions resources or incurs cost.
    """
    from src.finops.platform import FinOpsPlatform

    return FinOpsPlatform()


@lru_cache
def get_dr_platform() -> "DisasterRecoveryPlatform":
    """Return the disaster recovery platform singleton (V1.32 #152).

    Local model only: restore over existing data is refused
    without explicit approval and secrets never enter backups.
    """
    from src.dr.platform import DisasterRecoveryPlatform

    return DisasterRecoveryPlatform()


@lru_cache
def get_bc_platform() -> "BusinessContinuityPlatform":
    """Return the business continuity platform singleton (V1.32 #161).

    Local, organizational model only: BIA, activation criteria,
    roles and communication drafts that require human approval;
    nothing is sent by the system.
    """
    from src.bc.platform import BusinessContinuityPlatform

    return BusinessContinuityPlatform()


@lru_cache
def get_readiness_platform() -> "ReadinessPlatform":
    """Return the readiness platform singleton (V1.32 #163).

    Evidence-based local model only: checks without fresh
    evidence stay unknown; nothing is assumed ready.
    """
    from src.readiness.platform import ReadinessPlatform

    return ReadinessPlatform()


@lru_cache
def get_release_platform() -> "ReleasePlatform":
    """Return the release platform singleton (V1.32 #164).

    Evidence-based local gate only: without fresh evidence the
    verdict is NOT READY / insufficient data. Tagging or
    publishing a release requires the owner's approval and is
    not done by this system.
    """
    from src.release.platform import ReleasePlatform

    return ReleasePlatform()


@lru_cache
def get_cloud_architecture_platform() -> "CloudArchitecturePlatform":
    """Return the cloud architecture platform singleton (#119).

    Local/provider-neutral decision registry only; nothing here
    provisions cloud resources or moves real traffic.
    """
    from src.cloud_architecture.platform import CloudArchitecturePlatform

    return CloudArchitecturePlatform()


@lru_cache
def get_container_runtime_platform() -> "ContainerRuntimePlatform":
    """Return the container runtime platform singleton (#120).

    Local/provider-neutral contract model only; nothing here
    runs containers or moves real traffic.
    """
    from src.container_runtime.platform import ContainerRuntimePlatform

    return ContainerRuntimePlatform()


@lru_cache
def get_secrets_platform() -> "SecretsPlatform":
    """Return the secrets platform singleton (#121).

    Local/provider-neutral reference inventory only; never stores
    or returns secret values.
    """
    from src.secrets_management.platform import SecretsPlatform

    return SecretsPlatform()


@lru_cache
def get_compose_local_platform() -> "ComposeLocalPlatform":
    """Return the compose local platform singleton (#122).

    Declared-spec validation only; Docker is never executed and no
    runtime state is invented.
    """
    from src.compose_local.platform import ComposeLocalPlatform

    return ComposeLocalPlatform()


@lru_cache
def get_cicd_gates_platform() -> "CicdGatesPlatform":
    """Return the CI/CD gates platform singleton (#123).

    Declared gate inventory/validation only; CI is never executed
    and no workflow file is edited.
    """
    from src.cicd_gates.platform import CicdGatesPlatform

    return CicdGatesPlatform()


@lru_cache
def get_image_lifecycle_platform() -> "ImageLifecyclePlatform":
    """Return the image lifecycle platform singleton (#124).

    Declared image policy only; no registry is contacted and
    nothing is published, pulled or deleted.
    """
    from src.image_lifecycle.platform import ImageLifecyclePlatform

    return ImageLifecyclePlatform()


@lru_cache
def get_deployment_env_platform() -> "DeploymentEnvPlatform":
    """Return the deployment environment platform singleton (#125).

    Declared environment validation only; no infrastructure is
    provisioned and no cloud account is contacted.
    """
    from src.deployment_env.platform import DeploymentEnvPlatform

    return DeploymentEnvPlatform()


@lru_cache
def get_deployment_automation_platform() -> "DeploymentAutomation":
    """Return the deployment automation singleton (#126).

    Dry-run by default, production requires human approval; no real
    deployment is executed and no cloud/registry is contacted.
    """
    from src.deployment_automation import DeploymentAutomation

    return DeploymentAutomation()


@lru_cache
def get_production_health_platform() -> "ProductionHealthPlatform":
    """Return the production health platform singleton (#127).

    Declared health/readiness model only; no route probes, pages
    or recovers anything.
    """
    from src.production_health.platform import ProductionHealthPlatform

    return ProductionHealthPlatform()


@lru_cache
def get_backup_baseline_platform() -> "BackupBaselinePlatform":
    """Return the backup baseline platform singleton (#128).

    Declared classification/policy/evidence model only; no route
    copies, restores or deletes anything.
    """
    from src.backup_baseline.platform import BackupBaselinePlatform

    return BackupBaselinePlatform()


@lru_cache
def get_cost_resource_baseline_platform() -> "CostResourceBaselinePlatform":
    """Return the cost/resource baseline platform singleton (#129).

    Declared policies/inventory/thresholds only; no route provisions,
    deletes or bills anything.
    """
    from src.cost_resource_baseline.platform import (
        CostResourceBaselinePlatform,
    )

    return CostResourceBaselinePlatform()


@lru_cache
def get_cloud_security_platform() -> "CloudSecurityPlatform":
    """Return the cloud security hardening platform singleton (#130).

    Declared zones/services/policies/controls only; no route provisions
    or changes any infrastructure.
    """
    from src.cloud_security_hardening.platform import CloudSecurityPlatform

    return CloudSecurityPlatform()


@lru_cache
def get_iac_governance_platform() -> "IacGovernancePlatform":
    """Return the IaC governance platform singleton (#131).

    Declared modules/environments/plans/drift only; no route provisions,
    applies, destroys or contacts a cloud provider.
    """
    from src.iac_governance.platform import IacGovernancePlatform

    return IacGovernancePlatform()


@lru_cache
def get_ha_platform() -> "HAPlatform":
    """Return the HA platform singleton (#132).

    Declared topology/samples only; no route provisions infrastructure
    or executes failover.
    """
    from src.ha.platform import HAPlatform

    return HAPlatform()


@lru_cache
def get_service_comm_platform() -> "ServiceCommPlatform":
    """Return the service communication platform singleton (#133).

    Declared discovery/contracts/policies only; no route opens sockets
    or performs real DNS lookups.
    """
    from src.service_comm.platform import ServiceCommPlatform

    return ServiceCommPlatform()


@lru_cache
def get_persistence_platform() -> "PersistencePlatform":
    """Return the persistence platform singleton (#134).

    Declared data profiles only; no route connects to a database,
    moves data or executes DDL/deletion.
    """
    from src.persistence.platform import PersistencePlatform

    return PersistencePlatform()


@lru_cache
def get_telemetry_platform() -> "TelemetryPlatform":
    """Return the telemetry platform singleton (#135).

    Declared policy only; no route collects or exports telemetry.
    """
    from src.telemetry.platform import TelemetryPlatform

    return TelemetryPlatform()


@lru_cache
def get_security_posture_platform() -> "SecurityPosturePlatform":
    """Return the security posture platform singleton (#148).

    Declared posture snapshots only; no route scans a network, cloud
    account, registry or dependency index, and no score proves the
    system is secure.
    """
    from src.security_posture.platform import SecurityPosturePlatform

    return SecurityPosturePlatform()


@lru_cache
def get_cost_optimization_platform() -> "CostOptimizationPlatform":
    """Return the cost optimization platform singleton (#149).

    Declared optimization cycle only; no route executes a change,
    assumes a provider price or invents a saving.
    """
    from src.cost_optimization.platform import CostOptimizationPlatform

    return CostOptimizationPlatform()


@lru_cache
def get_security_architecture_platform() -> "SecurityArchitecturePlatform":
    """Return the security architecture platform singleton (#91).

    Declared architecture baseline only; no route authenticates,
    authorizes, scans or enforces anything at runtime, and a ready
    verdict never proves the system is secure.
    """
    from src.security_architecture.platform import (
        SecurityArchitecturePlatform,
    )

    return SecurityArchitecturePlatform()


@lru_cache
def get_authentication_platform() -> "AuthenticationBaselinePlatform":
    """Return the authentication baseline platform singleton (#92).

    Declared baseline only; no route accepts credential values or
    authenticates anyone, and ready never proves protection.
    """
    from src.authentication.config import AuthenticationConfig
    from src.authentication.platform import AuthenticationBaselinePlatform

    return AuthenticationBaselinePlatform(AuthenticationConfig.from_env())


@lru_cache
def get_authorization_platform() -> "AuthorizationPlatform":
    """Return the authorization platform singleton (#93).

    Declared baseline only; deny-by-default over declared policies,
    no credential values, ready never proves runtime protection.
    """
    from src.authorization.config import AuthorizationConfig
    from src.authorization.platform import AuthorizationPlatform

    return AuthorizationPlatform(AuthorizationConfig.from_env())


@lru_cache
def get_config_security_platform() -> "ConfigSecurityPlatform":
    """Return the config-security platform singleton (#95).

    Declared baseline only; declarations carry metadata, never secret
    values, and ready never proves no secret exists anywhere.
    """
    from src.config_security.config import ConfigSecurityConfig
    from src.config_security.platform import ConfigSecurityPlatform

    return ConfigSecurityPlatform(ConfigSecurityConfig.from_env())


@lru_cache
def get_data_protection_platform() -> "DataProtectionPlatform":
    """Return the data-protection platform singleton (#96).

    Declared baseline only; declarations carry metadata, never
    sensitive content, and ready never proves no leak at runtime.
    """
    from src.data_protection.config import DataProtectionConfig
    from src.data_protection.platform import DataProtectionPlatform

    return DataProtectionPlatform(DataProtectionConfig.from_env())


@lru_cache
def get_audit_trail_service() -> "AuditTrailService":
    """Return the audit-trail service singleton (#97).

    Structured, sanitized, hash-chained governance events;
    ready never proves every runtime action is audited.
    """
    from src.audit_trail.config import AuditTrailConfig
    from src.audit_trail.platform import AuditTrailService

    return AuditTrailService(AuditTrailConfig.from_env())


@lru_cache
def get_governance_platform() -> "GovernancePlatform":
    """Return the governance platform singleton (#98).

    Deny-by-default policy evaluation; ready never proves runtime
    components cannot bypass governance.
    """
    from src.governance.config import GovernanceConfig
    from src.governance.platform import GovernancePlatform

    return GovernancePlatform(GovernanceConfig.from_env())


@lru_cache
def get_security_suite_platform() -> "SecuritySuitePlatform":
    """Return the security-suite gate singleton (#99).

    Declared evidence only; ready never proves no bypass exists.
    """
    from src.security_suite.config import SecuritySuiteConfig
    from src.security_suite.platform import SecuritySuitePlatform

    return SecuritySuitePlatform(SecuritySuiteConfig.from_env())


@lru_cache
def get_security_docs_platform() -> "SecurityDocsPlatform":
    """Return the security-docs gate singleton (#100).

    Declared documentation coverage only; ready never proves runtime
    enforcement of every documented boundary.
    """
    from src.security_docs.config import SecurityDocsConfig
    from src.security_docs.platform import SecurityDocsPlatform

    return SecurityDocsPlatform(SecurityDocsConfig.from_env())


@lru_cache
def get_ui_architecture_platform() -> "UiArchitecturePlatform":
    """Return the UI-architecture gate singleton (#101).

    Declared blueprint coverage only; ready never proves the shipped
    UI matches the blueprint, tokens, or accessibility requirements.
    """
    from src.ui_architecture.config import UiArchitectureConfig
    from src.ui_architecture.platform import UiArchitecturePlatform

    return UiArchitecturePlatform(UiArchitectureConfig.from_env())


@lru_cache
def get_ui_shell_platform() -> "UiShellPlatform":
    """Return the UI application-shell gate singleton (#102).

    Declared shell coverage only; ready never proves a deployed UI
    is accessible or secure.
    """
    from src.ui_shell.config import UiShellConfig
    from src.ui_shell.platform import UiShellPlatform

    return UiShellPlatform(UiShellConfig.from_env())


@lru_cache
def get_ui_api_client_platform() -> "UiApiClientPlatform":
    """Return the UI API-client gate singleton (#103).

    Declared client coverage only; ready never proves contract
    compatibility or auth behaviour in a deployed frontend.
    """
    from src.ui_api_client.config import UiApiClientConfig
    from src.ui_api_client.platform import UiApiClientPlatform

    return UiApiClientPlatform(UiApiClientConfig.from_env())


def get_ui_auth_platform() -> "UiAuthPlatform":
    """Authentication & Authorization UI gate platform (#104).

    Declared-evidence gate only; the backend remains the authority
    for authentication and authorization. No credential value is
    accepted or stored by this platform.
    """
    from src.ui_auth.config import UiAuthConfig
    from src.ui_auth.platform import UiAuthPlatform

    return UiAuthPlatform(UiAuthConfig.from_env())


def get_ui_query_platform() -> "UiQueryPlatform":
    """Query Interface gate platform (#105).

    Declared-evidence gate only; it never accepts or runs queries.
    POST /ask remains the only query entry point and the backend
    remains authoritative for validation and authorization.
    """
    from src.ui_query.config import UiQueryConfig
    from src.ui_query.platform import UiQueryPlatform

    return UiQueryPlatform(UiQueryConfig.from_env())


def get_ui_execution_platform() -> "UiExecutionPlatform":
    """Execution Dashboard gate platform (#106).

    Declared-evidence gate only; it never reads or mutates real
    executions. The backend remains authoritative for execution
    state, authorization and cancellation support.
    """
    from src.ui_execution.config import UiExecutionConfig
    from src.ui_execution.platform import UiExecutionPlatform

    return UiExecutionPlatform(UiExecutionConfig.from_env())


def get_ui_trace_platform() -> "UiTracePlatform":
    """Cognitive Trace Visualization gate platform (#107).

    Declared-evidence gate only; it never reads or mutates real
    executions or traces. The backend remains authoritative for
    trace events, ordering and authorization.
    """
    from src.ui_trace.config import UiTraceConfig
    from src.ui_trace.platform import UiTracePlatform

    return UiTracePlatform(UiTraceConfig.from_env())


def get_ui_memory_knowledge_platform() -> "UiMemoryKnowledgePlatform":
    """Memory & Knowledge Views gate platform (#108).

    Declared-evidence gate only; it never reads or mutates real
    memory or knowledge. The backend remains authoritative for
    retrieval, relevance, sources and authorization.
    """
    from src.ui_memory_knowledge.config import UiMemoryKnowledgeConfig
    from src.ui_memory_knowledge.platform import UiMemoryKnowledgePlatform

    return UiMemoryKnowledgePlatform(UiMemoryKnowledgeConfig.from_env())


def get_ui_learning_evolution_platform() -> "UiLearningEvolutionPlatform":
    """Learning & Evolution Views gate platform (#109).

    Declared-evidence gate only; it never reads or mutates real
    learning or evolution state. The backend remains authoritative.
    """
    from src.ui_learning_evolution.config import UiLearningEvolutionConfig
    from src.ui_learning_evolution.platform import UiLearningEvolutionPlatform

    return UiLearningEvolutionPlatform(UiLearningEvolutionConfig.from_env())


def get_ui_history_platform() -> "UiHistoryPlatform":
    """Execution History gate platform (#110).

    Declared-evidence gate only; it never reads or mutates real
    execution history. The backend remains authoritative for
    pagination, sorting, filtering and authorization.
    """
    from src.ui_history.config import UiHistoryConfig
    from src.ui_history.platform import UiHistoryPlatform

    return UiHistoryPlatform(UiHistoryConfig.from_env())


def get_ui_states_platform() -> "UiStatesPlatform":
    """UI Error & Loading States gate platform (#111).

    Declared-evidence gate only; it never reads or mutates real
    execution or view data. The backend remains authoritative for
    status, authorization and error semantics.
    """
    from src.ui_states.config import UiStatesConfig
    from src.ui_states.platform import UiStatesPlatform

    return UiStatesPlatform(UiStatesConfig.from_env())


def get_ui_integration_platform() -> "UiIntegrationPlatform":
    """UI Integration Test Suite gate platform (#112).

    Declared-evidence gate only; the suite itself runs offline
    under Node with fixtures/mocks. Ready never proves a live
    backend, browser or screen reader was exercised.
    """
    from src.ui_integration.config import UiIntegrationConfig
    from src.ui_integration.platform import UiIntegrationPlatform

    return UiIntegrationPlatform(UiIntegrationConfig.from_env())


def get_ui_docs_platform() -> "UiDocsPlatform":
    """UI Architecture & UX Documentation gate platform (#113).

    Declared-evidence gate only; it never reads the repository.
    Ready never proves the UI behaves as documented in a real
    browser against a live backend.
    """
    from src.ui_docs.config import UiDocsConfig
    from src.ui_docs.platform import UiDocsPlatform

    return UiDocsPlatform(UiDocsConfig.from_env())


def get_ui_system_status_platform() -> "UiSystemStatusPlatform":
    """UI Observability & System Status Dashboard gate (#114).

    Declared-evidence gate only; it never reads the repository.
    Ready never proves live status in a real browser against a
    deployed backend.
    """
    from src.ui_system_status.config import UiSystemStatusConfig
    from src.ui_system_status.platform import UiSystemStatusPlatform

    return UiSystemStatusPlatform(UiSystemStatusConfig.from_env())


def get_ui_telemetry_platform() -> "UiTelemetryPlatform":
    """UI Performance & Telemetry gate platform (#115).

    Declared-evidence gate only; it never reads the repository.
    Ready never proves live telemetry in a real browser against a
    deployed backend.
    """
    from src.ui_telemetry.config import UiTelemetryConfig
    from src.ui_telemetry.platform import UiTelemetryPlatform

    return UiTelemetryPlatform(UiTelemetryConfig.from_env())

def get_ui_cognitive_dashboard_platform() -> "UiCognitiveDashboardPlatform":
    """Cognitive Dashboard gate platform (#116).

    Declared-evidence gate only; it never reads the repository.
    Ready never proves the dashboard live in a real browser against
    a deployed backend.
    """
    from src.ui_cognitive_dashboard.config import (
        UiCognitiveDashboardConfig,
    )
    from src.ui_cognitive_dashboard.platform import (
        UiCognitiveDashboardPlatform,
    )

    return UiCognitiveDashboardPlatform(
        UiCognitiveDashboardConfig.from_env())


def get_ui_e2e_flow_platform() -> "UiE2eFlowPlatform":
    """End-to-End Cognitive User Flow gate platform (#117).

    Declared-evidence gate only; it never reads the repository.
    Ready never proves the flow live in a real browser against a
    deployed backend.
    """
    from src.ui_e2e_flow.config import UiE2eFlowConfig
    from src.ui_e2e_flow.platform import UiE2eFlowPlatform

    return UiE2eFlowPlatform(UiE2eFlowConfig.from_env())


def get_ui_release_platform() -> "UiReleasePlatform":
    """UI Release Readiness gate platform (#118).

    Declared-evidence gate only; it never reads the repository.
    Ready never proves the UI release-ready in a real browser
    against a deployed backend.
    """
    from src.ui_release.config import UiReleaseConfig
    from src.ui_release.platform import UiReleasePlatform

    return UiReleasePlatform(UiReleaseConfig.from_env())


def get_client_learning_store() -> "ClientLearningStore":
    """Base isolada de aprendizado por cliente (gaps #346).

    Um arquivo JSON por (conta, contexto) sob
    LLM_CLIENT_LEARNING_DIR (padrao data/client-learning).
    """
    from src.client_learning.store import ClientLearningStore

    return ClientLearningStore()


def get_user_auth_store() -> "UserAuthStore":
    """Usuarios/sessoes do cadastro/login (gaps #346).

    JSON atomico local sob LLM_USER_AUTH_DIR
    (padrao data/user-auth); instancia unica por enquanto.
    """
    from src.user_auth.store import UserAuthStore

    return UserAuthStore()


def get_app_dataset_store() -> "AppDatasetStore":
    """Conjuntos enviados pelo app, isolados por conta/contexto.

    JSON atomico 0600 sob LLM_APP_DATASETS_DIR
    (padrao data/app-datasets); instancia unica por enquanto.
    """
    from src.app_datasets.store import AppDatasetStore

    return AppDatasetStore()


def get_companion_store() -> "CompanionStore":
    """Pareamento QR do app companheiro (gaps #346).

    JSON atomico 0600 sob LLM_COMPANION_DIR (padrao data/companion),
    somente hashes; instancia unica por enquanto.
    """
    from src.companion.store import CompanionStore

    return CompanionStore()
