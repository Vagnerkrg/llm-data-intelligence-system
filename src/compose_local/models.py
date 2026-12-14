"""Declared local Compose spec validation (issue #122).

Validates a *declared* docker-compose structure (services, health,
volumes, published ports, networks, dependencies) plus static text
checks. It never runs Docker, never reads secret values and never
invents runtime state: no declaration -> "insufficient data".
"""
from __future__ import annotations
import re
from .config import RESTART_POLICIES, SECRET_NAME_HINTS
_FORBIDDEN={"secret_value","password_value","token_value","api_key_value"}
def _reject_secrets(obj,path=""):
    if isinstance(obj,dict):
        for k,v in obj.items():
            if str(k).lower() in _FORBIDDEN: raise ValueError(f"secret value field rejected: {path}{k}")
            _reject_secrets(v,path+str(k)+".")
    elif isinstance(obj,list):
        for v in obj: _reject_secrets(v,path)
def _port_ok(p):
    s=str(p).strip().strip('"').strip("'")
    var=r"\$\{[A-Z_]+(?::-\d+)?\}"
    return bool(re.fullmatch(rf"(?:{var}|\d+)(?::\d+)?|(?:127\.0\.0\.1|localhost):(?:{var}|\d+):\d+",s))
def validate_spec(spec,config):
    """Return findings list of dicts {level,code,service,message}."""
    _reject_secrets(spec)
    f=[]
    def add(level,code,svc,msg): f.append({"level":level,"code":code,"service":svc,"message":msg})
    if not isinstance(spec,dict) or not spec.get("services"):
        add("error","no_services",None,"no services declared: insufficient data"); return f
    services=spec["services"]; volumes=spec.get("volumes") or {}; networks=spec.get("networks") or {}
    published=0
    for name,svc in services.items():
        svc=svc or {}
        if not (svc.get("image") or svc.get("build")):
            add("error","no_image_or_build",name,"service declares neither image nor build")
        img=str(svc.get("image") or "")
        if img.endswith(":latest") and "${" not in img:
            add("warning","latest_tag",name,"image pinned to :latest; declare a tag variable or digest")
        hc=svc.get("healthcheck") or {}
        if config.require_healthcheck and not hc.get("test"):
            add("error","no_healthcheck",name,"service has no healthcheck test declared")
        for k in ("interval","timeout","retries"):
            if hc.get("test") and k not in hc:
                add("warning","healthcheck_incomplete",name,f"healthcheck missing {k}")
        restart=svc.get("restart")
        if restart is not None and restart not in RESTART_POLICIES:
            add("error","bad_restart",name,f"restart policy {restart!r} not in {RESTART_POLICIES}")
        if restart is None:
            add("warning","no_restart",name,"no restart policy declared")
        for p in svc.get("ports") or []:
            published+=1
            if not _port_ok(p): add("error","bad_port",name,f"published port {p!r} not in declared host:container form")
            elif str(p).count(":")==0: add("warning","ephemeral_port",name,f"port {p!r} publishes an ephemeral host port")
        for v in svc.get("volumes") or []:
            src=str(v).split(":")[0]
            if src.startswith(("/",".","~")):
                add("warning","bind_mount",name,f"bind mount {src!r}; prefer named volumes for persistence")
            elif src not in volumes:
                add("error","undeclared_volume",name,f"volume {src!r} used but not declared in top-level volumes")
        for n in svc.get("networks") or []:
            if networks and n not in networks:
                add("error","undeclared_network",name,f"network {n!r} used but not declared")
        for dep,cond in (svc.get("depends_on") or {}).items() if isinstance(svc.get("depends_on"),dict) else []:
            if dep not in services: add("error","unknown_dependency",name,f"depends_on unknown service {dep!r}")
            elif isinstance(cond,dict) and cond.get("condition") not in (None,"service_started","service_healthy","service_completed_successfully"):
                add("error","bad_depends_condition",name,f"depends_on {dep} condition invalid")
        env=svc.get("environment") or []
        items=env.items() if isinstance(env,dict) else [str(e).split("=",1) for e in env]
        for item in items:
            k=item[0]; v=item[1] if len(item)>1 else ""
            if any(h in str(k).upper() for h in SECRET_NAME_HINTS) and v and "${" not in str(v):
                add("error","inline_secret",name,f"environment {k} looks like an inline secret value; use env_file/secret reference")
        if svc.get("privileged"): add("error","privileged",name,"privileged containers are not allowed locally")
        if str(svc.get("network_mode") or "")=="host":
            add("error","host_network",name,"network_mode host breaks network isolation")
    if published>config.max_published_ports:
        add("warning","many_published_ports",None,f"{published} published ports exceeds declared ceiling {config.max_published_ports}")
    return f
def analyze_compose_text(text):
    """Static checks over compose YAML text supplied by the caller."""
    f=[]
    def add(level,code,msg): f.append({"level":level,"code":code,"service":None,"message":msg})
    if not text or "services:" not in text:
        add("error","no_services_text","compose text has no services: section"); return f
    if "healthcheck:" not in text: add("error","no_healthcheck_text","no healthcheck declared in compose text")
    if "volumes:" not in text: add("warning","no_volumes_text","no volumes declared; persistence is ephemeral")
    if re.search(r"(?im)^\s*(LLM_API_KEY|GROQ_API_KEY|PASSWORD|SECRET|TOKEN)\s*[:=]\s*(?!\$\{)[^\s#]+",text):
        add("error","inline_secret_text","possible inline secret value in compose text")
    if "privileged: true" in text: add("error","privileged_text","privileged: true present")
    if "network_mode: host" in text or 'network_mode: "host"' in text:
        add("error","host_network_text","network_mode host present")
    return f
