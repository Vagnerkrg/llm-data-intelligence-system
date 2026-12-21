"""FastAPI application entrypoint."""

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.api.error_handlers import (
    api_exception_handler,
    application_exception_handler,
    generic_exception_handler,
    http_exception_handler,
    validation_exception_handler,
)
from src.api.exceptions import APIException
from src.api.health import router as health_router
from src.api.routes import router
from src.api.routes_capacity import router as capacity_router
from src.api.routes_performance import router as performance_router
from src.api.routes_async import router as async_router
from src.api.routes_networking import router as networking_router
from src.api.routes_database import router as database_router
from src.api.routes_autoscaling import router as autoscaling_router
from src.api.routes_finops import router as finops_router
from src.api.routes_dr import router as dr_router
from src.api.routes_bc import router as bc_router
from src.api.routes_readiness import router as readiness_router
from src.api.routes_release import router as release_router
from src.api.routes_cloud_architecture import router as cloud_architecture_router
from src.api.routes_container_runtime import router as container_runtime_router
from src.api.routes_secrets_management import router as secrets_management_router
from src.api.routes_compose_local import router as compose_local_router
from src.api.routes_cicd_gates import router as cicd_gates_router
from src.api.routes_image_lifecycle import router as image_lifecycle_router
from src.api.routes_deployment_env import router as deployment_env_router
from src.api.routes_deployment_automation import router as deployment_automation_router
from src.api.routes_production_health import router as production_health_router
from src.api.routes_backup_baseline import router as backup_baseline_router
from src.api.routes_cost_resource_baseline import (
    router as cost_resource_baseline_router,
)
from src.api.routes_cloud_security_hardening import (
    router as cloud_security_hardening_router,
)
from src.api.routes_iac_governance import (
    router as iac_governance_router,
)
from src.api.routes_ha import router as ha_router
from src.api.routes_service_comm import router as service_comm_router
from src.api.routes_persistence import router as persistence_router
from src.api.routes_telemetry import router as telemetry_router
from src.api.routes_security_posture import (
    router as security_posture_router,
)
from src.api.routes_cost_optimization import (
    router as cost_optimization_router,
)
from src.api.routes_security_architecture import (
    router as security_architecture_router,
)
from src.api.routes_authentication import (
    router as authentication_router,
)
from src.api.routes_authorization import (
    router as authorization_router,
)
from src.api.routes_observability import (
    router as observability_router,
)
from src.api.routes_input_security import (
    router as input_security_router,
)
from src.api.routes_config_security import (
    router as config_security_router,
)
from src.api.routes_data_protection import (
    router as data_protection_router,
)
from src.api.routes_audit_trail import (
    router as audit_trail_router,
)
from src.api.routes_governance import (
    router as governance_router,
)
from src.api.routes_security_suite import (
    router as security_suite_router,
)
from src.api.routes_security_docs import (
    router as security_docs_router,
)
from src.api.routes_ui_architecture import (
    router as ui_architecture_router,
)
from src.api.routes_ui_shell import (
    router as ui_shell_router,
)
from src.api.routes_ui_api_client import (
    router as ui_api_client_router,
)
from src.api.routes_ui_auth import router as ui_auth_router
from src.api.routes_ui_query import router as ui_query_router
from src.api.routes_ui_execution import router as ui_execution_router
from src.api.routes_ui_trace import router as ui_trace_router
from src.api.routes_ui_memory_knowledge import (
    router as ui_memory_knowledge_router,
)
from src.api.routes_ui_learning_evolution import (
    router as ui_learning_evolution_router,
)
from src.api.routes_ui_history import router as ui_history_router
from src.api.routes_ui_states import router as ui_states_router
from src.api.routes_ui_integration import (
    router as ui_integration_router,
)
from src.api.routes_ui_docs import router as ui_docs_router
from src.api.routes_ui_system_status import (
    router as ui_system_status_router,
)
from src.api.routes_ui_telemetry import router as ui_telemetry_router
from src.api.routes_ui_cognitive_dashboard import (
    router as ui_cognitive_dashboard_router,
)
from src.api.routes_ui_e2e_flow import router as ui_e2e_flow_router
from src.api.routes_ui_release import router as ui_release_router
from src.api.routes_app_datasets import (
    router as app_datasets_router,
)
from src.api.routes_companion import router as companion_router
from src.api.routes_client_learning import (
    router as client_learning_router,
)
from src.api.routes_screens import router as screens_router
from src.api.routes_user_auth import router as user_auth_router
from src.api.security_headers import SecurityHeadersMiddleware
from src.input_security.middleware import InputSecurityMiddleware
from src.core.exceptions import ApplicationException

app = FastAPI(
    title="LLM Data Intelligence System",
    version="1.29.0",
    description="Cognitive Intelligence API",
)


# V1.30 (#175): security headers on every response, success and error
# alike. User middleware wraps the exception handlers.
# Input security (#94): explicit size/depth/structure limits before
# routing and schema validation. Added before the security-headers
# middleware so rejection responses still carry security headers.
app.add_middleware(
    InputSecurityMiddleware,
)
app.add_middleware(
    SecurityHeadersMiddleware,
)


# V1.30 (#173): register the canonical error handlers defined in V1.29.
# Every error from the real app now uses the {"error": {...}} envelope;
# Starlette resolves handlers by exception MRO, so the specific handlers
# win over the generic Exception handler.
app.add_exception_handler(
    APIException,
    api_exception_handler,
)
app.add_exception_handler(
    RequestValidationError,
    validation_exception_handler,
)
app.add_exception_handler(
    StarletteHTTPException,
    http_exception_handler,
)
app.add_exception_handler(
    ApplicationException,
    application_exception_handler,
)
app.add_exception_handler(
    Exception,
    generic_exception_handler,
)


app.include_router(
    router,
)

# V1.32 (#158): async processing routes (cache/queue/workers).
# Reads accept the read-only key; state changes need execute scope.
app.include_router(
    async_router,
)

# V1.32 (#153): the health router existed but was never included in the
# secured app (dead code found by the V1.29 audit). Containers and
# Kubernetes probes need a public liveness endpoint, so GET /health is
# wired in here. It returns status/app/version/environment only — no
# secret and no request data — and stays unauthenticated by design,
# like every health endpoint.
app.include_router(
    health_router,
)

# V1.32 (#150): capacity planning & auto-scaling routes.
app.include_router(
    capacity_router,
)
# V1.32 (#151): performance engineering routes — load runs, gates,
# baselines, alerts, reports and the dashboard. Reads accept the
# read-only key; running a scenario or changing state needs the
# execute scope. The API only runs the in-process ``noop`` target;
# HTTP targets belong to ``scripts/run_load_test.py``.
app.include_router(
    performance_router,
)
# V1.32 (#159): observability routes — Prometheus metrics, readiness
# and the observability API (SLOs, alerts, dashboards, cost).
# /ready stays public like /health; every other observability
# endpoint requires an API key (read scope is enough).
app.include_router(
    observability_router,
)
# V1.32 (#156): networking routes — local/provider-neutral model
# (segmentation, deny-by-default policy, egress allowlist, load
# balancer recommendation, TLS lifecycle, alerts). Reads accept the
# read-only key; evaluations need the execute scope. Nothing
# provisions cloud resources or moves real traffic.
app.include_router(
    networking_router,
)
# V1.32 (#157): database routes — local/provider-neutral model
# (catalog, migrations plan, governance, health). Nothing provisions
# managed services, runs DDL or touches real data.
app.include_router(
    database_router,
)

# V1.32 (#160): autoscaling routes — local/provider-neutral model
# (pools, thresholds, cooldowns, cost 0.0). Nothing provisions
# instances or moves real traffic.
app.include_router(
    autoscaling_router,
)

# V1.32 (#162): finops routes — local/provider-neutral model
# (budgets declared only, cost 0.0). Nothing provisions resources,
# moves traffic or incurs cost.
app.include_router(
    finops_router,
)

# V1.32 (#152): disaster recovery routes — local backup/restore
# model. Restore over existing data requires explicit approval;
# secrets never enter backups.
app.include_router(
    dr_router,
)

# V1.32 (#161): business continuity routes — local organizational
# model (BIA, activation, roles, communication drafts). Drafts
# require human approval; nothing is sent by the system.
app.include_router(
    bc_router,
)

# V1.32 (#163): readiness routes — evidence-based local model.
# A check without fresh evidence is unknown, never assumed ready.
app.include_router(
    readiness_router,
)

# V1.32 (#164): final integration & release routes — evidence-based
# local gate. READY/tag/release only with fresh evidence and the
# owner's approval; nothing here deploys, tags or publishes.
app.include_router(
    release_router,
)

# Cloud foundation (#119): cloud architecture decision registry.
# Local/provider-neutral model only; nothing provisions cloud.
app.include_router(
    cloud_architecture_router,
)

# Cloud foundation (#120): container runtime contract.
# Local/provider-neutral model only; nothing runs containers.
app.include_router(
    container_runtime_router,
)

# Cloud foundation (#121): secrets reference inventory.
# References only; no secret values are accepted or returned.
app.include_router(
    secrets_management_router,
)

# Cloud foundation (#122): declared local Compose validation.
# Static validation only; Docker is never executed.
app.include_router(
    compose_local_router,
)

# Cloud foundation (#123): declared CI/CD gate inventory.
# Static validation only; CI is never executed and workflow never edited.
app.include_router(
    cicd_gates_router,
)

# Cloud foundation (#124): declared image lifecycle policy.
# No registry is contacted; nothing is published or deleted.
app.include_router(
    image_lifecycle_router,
)

# Cloud foundation (#125): declared deployment environment validation.
# Static validation only; no infrastructure is provisioned.
app.include_router(
    deployment_env_router,
)

# Cloud foundation (#126): safe deployment automation model.
# Dry-run by default; no real deployment or cloud contact.
app.include_router(
    deployment_automation_router,
)

# Cloud foundation (#127): production health & operational readiness.
# Declared checks/observations only; nothing is probed or recovered.
app.include_router(
    production_health_router,
)

# Cloud foundation (#128): backup/recovery baseline model.
# Declared policy/evidence only; nothing is copied or restored.
app.include_router(
    backup_baseline_router,
)

# Cloud foundation (#129): cost/resource governance baseline.
# Declared policies/inventory only; nothing is provisioned or deleted.
app.include_router(
    cost_resource_baseline_router,
)

# Cloud foundation (#130): cloud security hardening baseline.
# Declared zones/policies/controls only; nothing is provisioned.
app.include_router(
    cloud_security_hardening_router,
)

# Cloud foundation (#131): IaC governance & reproducibility baseline.
# Declared modules/environments/plans only; nothing is applied.
app.include_router(
    iac_governance_router,
)

# Cloud first wave (#132): high availability baseline model.
# Declared topology/samples only; no failover is executed.
app.include_router(
    ha_router,
)

# Cloud first wave (#133): service communication baseline model.
# Declared discovery/contracts only; no sockets or real DNS.
app.include_router(
    service_comm_router,
)

# Cloud first wave (#134): data & persistence architecture model.
# Declared profiles only; nothing connects to a database or moves data.
app.include_router(
    persistence_router,
)

# Cloud first wave (#135): telemetry policy model.
# Declared catalog/sampling/retention only; no collector or export.
app.include_router(
    telemetry_router,
)

# Cloud security posture (#148): declared posture validation model.
# Snapshots are declared only; nothing is scanned externally and a
# high score never proves the system is secure. Reads accept the
# read-only key; recording snapshots/transitions/exceptions needs
# the execute scope.
app.include_router(
    security_posture_router,
)

# Cloud cost optimization & FinOps governance (#149): declared
# optimization cycle only. Savings are never invented (declared
# baseline minus declared measurement, same currency/period, else
# insufficient data); implementation is recorded, never executed
# here. Reads accept the read-only key; mutations need execute scope.
app.include_router(
    cost_optimization_router,
)

# Security & Governance architecture (#91): declared baseline only.
# Boundaries/relations/principles/policies are declared and reviewed;
# no route authenticates, authorizes or enforces anything at runtime
# and "ready" never proves the system is secure. Reads accept the
# read-only key; declarations/approvals need the execute scope.
app.include_router(
    security_architecture_router,
)

# Authentication baseline (#92): declared baseline only, complementing
# the runtime API-key auth (#171) without duplicating it. No route
# accepts credential values or authenticates anyone; ready never
# proves an endpoint is protected. Reads: read key; mutations: execute.
app.include_router(
    authentication_router,
)

# Authorization & access control (#93): declared baseline only,
# complementing authentication (#92). Deny-by-default evaluation over
# declared policies; no runtime endpoint is rewired through
# AuthorizationService yet and ready never proves protection.
# Reads: read key; mutations: execute scope.
app.include_router(
    authorization_router,
)

# Input security (#94): limits summary and structural validation.
# The middleware above enforces limits on every request; this router
# only reports limits and validates a payload without echoing it.
# Reads: read key; mutations: execute scope.
app.include_router(
    input_security_router,
)

# Secrets & configuration security (#95): typed config split into
# public/private/secret, SecretValue wrapping, redaction and leakage
# scan. No route accepts or returns a secret value; ready never
# proves no secret exists anywhere. Reads: read key; mutations: execute.
app.include_router(
    config_security_router,
)

# Data protection & secure logging (#96): classification-driven
# redaction/masking, secure formatters, prompt/response minimization.
# No route echoes a secret value; ready never proves no leak exists.
app.include_router(
    data_protection_router,
)

# Audit trail & governance events (#97): structured, sanitized,
# hash-chained events independent from operational logging.
# Ready never proves every runtime action is audited.
app.include_router(
    audit_trail_router,
)

# Tool & cognitive governance (#98): deny-by-default policy evaluation
# for tools/cognitive/evolution actions, ALLOW receipts anti-bypass.
# Ready never proves runtime components cannot bypass governance.
app.include_router(
    governance_router,
)

# Security test suite (#99): declared-evidence gate over the #92-#98
# boundaries. Ready never proves no bypass exists.
app.include_router(
    security_suite_router,
)

# Security & governance documentation (#100): consolidated docs index
# plus declared-coverage gate. Ready never proves runtime enforcement.
app.include_router(
    security_docs_router,
)

# UI architecture & design system (#101): declared blueprint gate plus
# design tokens. Ready never proves the shipped UI matches the blueprint.
app.include_router(
    ui_architecture_router,
)

# UI application shell (#102): shell frontend files plus declared
# coverage gate. Ready never proves a deployed UI is accessible/secure.
app.include_router(
    ui_shell_router,
)

# UI API client layer (#103): frontend client files plus declared
# coverage gate. Ready never proves contract compatibility in deployment.
app.include_router(
    ui_api_client_router,
)

# Authentication & Authorization UI (#104): frontend auth layer plus
# declared coverage gate. Backend remains the authority; ready never
# proves a real session provider is wired in deployment.
app.include_router(
    ui_auth_router,
)

# Query Interface (#105): frontend query page plus declared coverage
# gate. POST /ask remains the only query entry point; ready never
# proves the page works against a deployed backend.
app.include_router(
    ui_query_router,
)

# Execution Dashboard (#106): frontend execution page plus declared
# coverage gate. Backend remains source of truth for execution state;
# ready never proves the dashboard works against a deployed backend.
app.include_router(
    ui_execution_router,
)

# Cognitive Trace Visualization (#107): frontend trace page plus
# declared coverage gate. Backend remains source of truth for trace
# events and their order; ready never proves the view works against
# a deployed backend.
app.include_router(
    ui_trace_router,
)

# Memory & Knowledge Views (#108): frontend retrieval pages plus
# declared coverage gate. Backend remains source of truth; ready
# never proves the views work against a deployed backend.
app.include_router(
    ui_memory_knowledge_router,
)

# Learning & Evolution Views (#109): frontend pages plus declared
# coverage gate. Backend remains source of truth; ready never proves
# the views work against a deployed backend.
app.include_router(
    ui_learning_evolution_router,
)

# Execution History (#110): frontend history page plus declared
# coverage gate. Backend remains source of truth; ready never
# proves the page works against a deployed backend.
app.include_router(
    ui_history_router,
)

# UI Error & Loading States (#111): frontend state layer plus
# declared coverage gate. Backend remains source of truth; ready
# never proves every live view renders every state accessibly.
app.include_router(
    ui_states_router,
)

# UI Integration Test Suite (#112): offline cross-layer suite plus
# declared coverage gate. Ready never proves a live backend,
# browser, screen reader or responsive device was exercised.
app.include_router(
    ui_integration_router,
)

# UI Architecture & UX Documentation (#113): consolidated docs plus
# declared coverage gate. Ready never proves the UI behaves as
# documented in a real browser against a live backend.
app.include_router(
    ui_docs_router,
)

# UI Observability & System Status Dashboard (#114): declared
# coverage gate. Ready never proves live status in a real browser
# against a deployed backend.
app.include_router(
    ui_system_status_router,
)

# UI Performance & Telemetry (#115): declared coverage gate.
# Ready never proves live telemetry in a real browser; telemetry
# stays disabled by default and never captures query/secret data.
app.include_router(
    ui_telemetry_router,
)

# Cognitive Dashboard (#116): declared coverage gate. Ready never
# proves the dashboard live in a real browser against a deployed
# backend; undeclared sections stay partial.
app.include_router(
    ui_cognitive_dashboard_router,
)

# End-to-End Cognitive User Flow (#117): declared coverage gate.
# Ready never proves the flow live in a real browser against a
# deployed backend; context preservation only, no invented states.
app.include_router(
    ui_e2e_flow_router,
)

# UI Release Readiness & Hardening (#118): declared-evidence gate.
# Ready never proves the UI release-ready in a real browser against
# a deployed backend; open critical/high findings block the gate.
app.include_router(
    ui_release_router,
)

# Gaps #346: aprendizado isolado por cliente (base propria por
# conta/contexto, consentimento explicito, sem misturar clientes).
app.include_router(
    client_learning_router,
)

# Gaps #346: cadastro/login/logout com sessao por usuario.
app.include_router(
    user_auth_router,
)

# Gaps #346: fluxo do app (upload isolado + pergunta com fontes),
# somente por sessao valida da propria conta.
app.include_router(
    app_datasets_router,
)

# Gaps #346 / #260: pareamento QR do app companheiro, isolado por
# conta, token somente como hash, pergunta com fontes.
app.include_router(
    companion_router,
)

# Gaps #346 / #257: telas reais servidas em /app e artes oficiais
# de branding decodificadas em /assets/branding/*.
app.include_router(
    screens_router,
)
