"""Declared deployment-environment readiness over existing provider-neutral IaC.

Issue #125. Complements #144 (config parity/drift): this module validates the
declared infrastructure shape per environment (network, API, UI, persistence,
storage, observability) against the existing Dockerfile/Compose/k8s IaC.
Nothing is provisioned, no cloud is contacted, no secret value is read.
Undeclared = "insufficient data", never invented.
"""
from __future__ import annotations
import re
from .config import DeploymentEnvConfig
from .store import JsonlStore, reject_secrets

ENVIRONMENTS=("development","testing","staging","production")
STRICT={"staging","production"}
COMPONENTS=("network","api","ui","persistence","storage","observability")
TARGETS={"compose","kubernetes","provider_neutral"}
RESTART={"no","always","on-failure","unless-stopped"}
DIGEST=re.compile(r"@sha256:[0-9a-f]{64}$")
ENV_NAME=re.compile(r"^[A-Z][A-Z0-9_]*$")

class DeploymentEnvPlatform:
    def __init__(self,config=None,store=None):
        self.config=config or DeploymentEnvConfig()
        self.store=store or JsonlStore(self.config.store_path)
        self.environments={}
        for rec in self.store.load():
            if rec.get("kind")=="environment": self.environments[rec["spec"]["environment"]]=rec["spec"]

    def declare_environment(self,spec):
        reject_secrets(spec)
        env=spec.get("environment")
        if env not in ENVIRONMENTS: raise ValueError(f"unknown environment: {env}")
        if spec.get("target") not in TARGETS: raise ValueError("target must be compose, kubernetes or provider_neutral")
        if not spec.get("declared_by"): raise ValueError("declared_by is required")
        self.environments[env]=spec
        self.store.append({"kind":"environment","spec":spec})
        return self.evaluate(env)

    def evaluate(self,env):
        spec=self.environments.get(env)
        if not spec:
            return {"environment":env,"verdict":"insufficient data","findings":[],
                    "missing_components":list(COMPONENTS),"cost":0.0}
        findings=[]; strict=env in STRICT
        def err(code,msg): findings.append({"severity":"error","code":code,"message":msg})
        def warn(code,msg): findings.append({"severity":"warning","code":code,"message":msg})
        comps=spec.get("components") or {}
        missing=[c for c in COMPONENTS if c not in comps]
        for c in missing: err("missing_component",f"component not declared: {c}")
        # image: immutable in strict
        image=spec.get("image") or ""
        if not image: err("image_missing","image reference not declared")
        elif strict and self.config.require_digest_in_strict and not DIGEST.search(image):
            err("image_not_pinned","strict environments require image pinned by sha256 digest")
        elif image.endswith(":latest"): warn("image_mutable","mutable :latest tag declared")
        # network isolation / ingress / TLS
        net=comps.get("network") or {}
        if net.get("isolation") not in ("private","segmented"):
            err("network_isolation","network isolation must be declared private or segmented")
        if net.get("public_ingress"):
            if strict and not net.get("tls"): err("tls_required","public ingress in strict environment requires TLS")
            if not net.get("dns_name"): warn("dns_missing","public ingress without declared DNS name")
        # services api/ui
        services={}
        for name in ("api","ui"):
            svc=comps.get(name) or {}; services[name]=svc
            if not svc: continue
            for probe in ("health_path","readiness_path"):
                if not str(svc.get(probe,"")).startswith("/"):
                    err("probe_missing",f"{name} {probe} must be declared as a path")
            if strict and not str(svc.get("liveness_path","")).startswith("/"):
                warn("liveness_missing",f"{name} liveness_path not declared")
            if svc.get("restart_policy") not in RESTART:
                err("restart_policy",f"{name} restart_policy invalid or undeclared")
            rep=svc.get("replicas")
            if not isinstance(rep,int) or rep<1 or rep>self.config.max_replicas:
                err("replicas",f"{name} replicas must be declared between 1 and {self.config.max_replicas}")
            res=svc.get("resources") or {}
            for k in ("cpu_request","cpu_limit","memory_request_mb","memory_limit_mb"):
                if not isinstance(res.get(k),(int,float)) or res[k]<=0:
                    err("resources",f"{name} resources.{k} must be declared positive")
            if isinstance(res.get("cpu_request"),(int,float)) and isinstance(res.get("cpu_limit"),(int,float)) and res["cpu_request"]>res["cpu_limit"]:
                err("resources_order",f"{name} cpu_request exceeds cpu_limit")
            if isinstance(res.get("memory_request_mb"),(int,float)) and isinstance(res.get("memory_limit_mb"),(int,float)) and res["memory_request_mb"]>res["memory_limit_mb"]:
                err("resources_order",f"{name} memory_request exceeds memory_limit")
            for dep in svc.get("depends_on") or []:
                if dep not in COMPONENTS and dep not in services:
                    err("dependency_unknown",f"{name} depends on undeclared component: {dep}")
        # persistence / storage: never ephemeral-only in strict
        for name in ("persistence","storage"):
            comp=comps.get(name) or {}
            if not comp: continue
            if strict and comp.get("ephemeral_only"):
                err("ephemeral_persistence",f"{name} cannot be ephemeral-only in strict environment")
            if not comp.get("volume"): err("volume_missing",f"{name} persistent volume not declared")
            if strict and not comp.get("backup_strategy"):
                err("backup_missing",f"{name} backup strategy required in strict environment")
            if not comp.get("lifecycle"): warn("lifecycle_missing",f"{name} storage lifecycle not declared")
        # observability
        obs=comps.get("observability") or {}
        if obs:
            for k in ("logging","metrics"):
                if not obs.get(k): err("observability_missing",f"observability {k} not declared")
            if strict and not obs.get("tracing"): warn("tracing_missing","tracing not declared in strict environment")
        # env vars: names only; secret references only
        for name in spec.get("env_var_names") or []:
            if not ENV_NAME.match(str(name)): err("env_var_name",f"invalid env var name: {name}")
            if "=" in str(name): err("env_var_value","env var values must not be declared, names only")
        for ref in spec.get("secret_refs") or []:
            if not isinstance(ref,dict) or not ref.get("name") or not ref.get("reference"):
                err("secret_ref","secret references require name and opaque reference")
            elif "=" in str(ref.get("reference")):
                err("secret_ref_value","secret reference looks like a value assignment")
        if strict and not spec.get("secret_refs"):
            err("secret_refs_missing","strict environment requires declared secret references")
        if strict and not spec.get("rollback_image"):
            err("rollback_missing","strict environment requires declared rollback image")
        errors=[f for f in findings if f["severity"]=="error"]
        verdict="blocked" if errors else "ready"
        return {"environment":env,"target":spec.get("target"),"verdict":verdict,
                "findings":findings,"missing_components":missing,
                "components_declared":len(COMPONENTS)-len(missing),"cost":0.0}

    def dashboard(self):
        envs={e:self.evaluate(e) for e in ENVIRONMENTS}
        declared=[e for e in ENVIRONMENTS if e in self.environments]
        return {"environments":envs,"declared":declared,
                "ready":[e for e in declared if envs[e]["verdict"]=="ready"],
                "blocked":[e for e in declared if envs[e]["verdict"]=="blocked"],
                "insufficient_data":[e for e in ENVIRONMENTS if e not in self.environments],
                "cost":0.0,"note":"declared readiness only; nothing provisioned"}
