"""Núcleo da automação segura de deployment (issue #126).

Diferença para a #137 (estratégia de release/promoção): aqui é a MECÂNICA
segura de executar um deployment — plano idempotente, dry-run, trava de
concorrência por ambiente, aprovação, timeout/cancelamento, retry limitado
e rollback planejado. Nada aqui contata nuvem, registry ou rede: o executor
é um plano auditável; a execução real é do pipeline (#123/#190) já existente.
Somente artefatos validados e imutáveis (digest) podem ser promovidos.
"""
from __future__ import annotations
import hashlib, re
from dataclasses import dataclass, field, asdict
from .config import ENVIRONMENTS, NEXT_ENV, AutomationConfig

_DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")
_SHA = re.compile(r"^[0-9a-f]{7,40}$")
STATES = ("planned","awaiting_approval","approved","running","verifying",
          "succeeded","failed","rolled_back","cancelled","timed_out")
TERMINAL = ("succeeded","failed","rolled_back","cancelled","timed_out")

def idempotency_key(environment: str, image_digest: str, commit_sha: str) -> str:
    """Mesma entrada -> mesma chave: reexecutar o plano não duplica deployment."""
    raw = f"{environment}|{image_digest}|{commit_sha}".encode()
    return hashlib.sha256(raw).hexdigest()[:32]

@dataclass
class DeploymentRequest:
    environment: str
    image: str                 # nome da imagem (sem tag mutável para production)
    image_digest: str          # sha256:... imutável, obrigatório
    commit_sha: str
    requested_by: str
    validated: bool = False    # artefato passou CI/security (#123/#124)
    validated_in: str | None = None   # ambiente anterior onde foi validado
    previous_known_good_digest: str | None = None
    dry_run: bool | None = None
    approval: dict | None = None      # {"approver": str, "change_id": str}
    pre_checks: dict = field(default_factory=dict)   # nome -> bool declarado
    post_checks: dict = field(default_factory=dict)

    def validate(self, cfg: AutomationConfig) -> list[str]:
        errs = []
        if self.environment not in ENVIRONMENTS:
            errs.append(f"unknown environment: {self.environment}")
        if not _DIGEST.match(self.image_digest or ""):
            errs.append("image_digest must be an immutable sha256 digest")
        if not _SHA.match(self.commit_sha or ""):
            errs.append("commit_sha invalid")
        if not self.validated:
            errs.append("unvalidated artifact cannot be deployed")
        if self.environment == "production":
            if ":latest" in (self.image or ""):
                errs.append("production requires immutable image reference")
            if self.validated_in != "staging":
                errs.append("production artifact must be validated in staging first")
            if cfg.require_production_approval:
                ap = self.approval or {}
                if not ap.get("approver") or not ap.get("change_id"):
                    errs.append("production requires approval with approver and change_id")
                elif ap.get("approver") == self.requested_by:
                    errs.append("approver must differ from requester")
        if self.environment == "staging" and self.validated_in not in (None, "development"):
            errs.append("staging artifact must come from development validation")
        for name, ok in (self.pre_checks or {}).items():
            if ok is not True:
                errs.append(f"pre-deployment check not passing: {name}")
        return errs

@dataclass
class DeploymentPlan:
    key: str
    environment: str
    image: str
    image_digest: str
    commit_sha: str
    dry_run: bool
    steps: list
    rollback_steps: list
    state: str = "planned"
    attempts: int = 0
    audit: list = field(default_factory=list)

    def to_dict(self): return asdict(self)

def build_plan(req: DeploymentRequest, cfg: AutomationConfig) -> DeploymentPlan:
    dry = cfg.dry_run_default if req.dry_run is None else req.dry_run
    steps = [
        {"step": "verify_artifact", "detail": f"{req.image}@{req.image_digest}"},
        {"step": "acquire_environment_lock", "detail": req.environment},
        {"step": "pre_deployment_checks", "detail": sorted((req.pre_checks or {}).keys())},
        {"step": "deploy", "detail": "dry-run: no changes applied" if dry else "apply via pipeline"},
        {"step": "health_validation", "detail": "declared evidence required"},
        {"step": "smoke_tests", "detail": "declared evidence required"},
        {"step": "post_deployment_checks", "detail": sorted((req.post_checks or {}).keys())},
        {"step": "release_environment_lock", "detail": req.environment},
    ]
    rollback = []
    if req.previous_known_good_digest and _DIGEST.match(req.previous_known_good_digest):
        rollback = [
            {"step": "rollback_to_previous_known_good",
             "detail": f"{req.image}@{req.previous_known_good_digest}"},
            {"step": "health_validation", "detail": "declared evidence required"},
        ]
    return DeploymentPlan(
        key=idempotency_key(req.environment, req.image_digest, req.commit_sha),
        environment=req.environment, image=req.image,
        image_digest=req.image_digest, commit_sha=req.commit_sha,
        dry_run=dry, steps=steps, rollback_steps=rollback)

class ConcurrencyGuard:
    """Uma trava por ambiente: deployments conflitantes são recusados."""
    def __init__(self): self._held: dict[str, str] = {}
    def acquire(self, environment: str, key: str) -> bool:
        holder = self._held.get(environment)
        if holder is None or holder == key:
            self._held[environment] = key; return True
        return False
    def release(self, environment: str, key: str) -> None:
        if self._held.get(environment) == key:
            del self._held[environment]
    def holder(self, environment: str): return self._held.get(environment)
