"""Container runtime contract validation (issue #120).

Validates a *declared* container runtime contract and statically analyzes
Dockerfile / compose text supplied by the caller. Nothing here talks to a
Docker daemon, builds images, or invents measurements: absent declarations
produce "insufficient data" and the gate fails closed.
"""
import re
from datetime import datetime, timezone

SECRET_HINTS=("secret","password","token","api_key","private_key","credential")
REQUIRED_FIELDS=("service","environment","user","healthcheck","resources",
                 "signals","filesystem","security","image")
STRICT_ENVIRONMENTS=("staging","production")

def _now(): return datetime.now(timezone.utc).isoformat()
def _reject_secrets(obj,path=""):
    if isinstance(obj,dict):
        for k,v in obj.items():
            lk=str(k).lower()
            if any(h in lk for h in SECRET_HINTS) and lk not in ("secret_names","secrets_baked_in_image"):
                raise ValueError(f"secret-like field rejected: {path}{k}")
            _reject_secrets(v,path+str(k)+".")
    elif isinstance(obj,list):
        for i in obj: _reject_secrets(i,path)

def validate_contract(payload, config):
    """Return findings list; each: {check,status,detail}. status pass/fail/unknown."""
    _reject_secrets(payload)
    f=[]
    def add(check,status,detail): f.append({"check":check,"status":status,"detail":detail})
    env=payload.get("environment")
    strict=env in STRICT_ENVIRONMENTS
    # user
    user=payload.get("user")
    if user is None: add("non_root_user","unknown","user not declared")
    elif str(user).split(":")[0] in ("root","0",""): add("non_root_user","fail","container runs as root")
    else:
        uid=str(user).split(":")[0]
        if uid.isdigit() and int(uid)<1000: add("non_root_user","fail",f"uid {uid} is a system uid")
        else: add("non_root_user","pass",f"non-root user {user}")
    # healthcheck
    hc=payload.get("healthcheck")
    if not isinstance(hc,dict): add("healthcheck","unknown","healthcheck not declared")
    else:
        ok=all(isinstance(hc.get(k),(int,float)) and hc[k]>0 for k in ("interval_seconds","timeout_seconds","retries"))
        if not ok: add("healthcheck","fail","healthcheck needs positive interval/timeout/retries")
        elif hc["timeout_seconds"]>=hc["interval_seconds"]: add("healthcheck","fail","timeout must be < interval")
        elif hc["interval_seconds"]>config.max_health_interval_seconds: add("healthcheck","fail","interval above ceiling")
        elif not hc.get("path"): add("healthcheck","fail","healthcheck path not declared")
        else: add("healthcheck","pass",f"{hc['path']} every {hc['interval_seconds']}s")
    # resources
    res=payload.get("resources")
    if not isinstance(res,dict): add("resource_limits","unknown","resource limits not declared")
    else:
        missing=[k for k in ("memory_mb","cpus","pids_limit") if not isinstance(res.get(k),(int,float)) or res[k]<=0]
        if missing: add("resource_limits","fail","missing/invalid limits: "+",".join(missing))
        elif res["memory_mb"]>config.max_memory_mb or res["cpus"]>config.max_cpus or res["pids_limit"]>config.max_pids:
            add("resource_limits","fail","declared limit above configured ceiling")
        else: add("resource_limits","pass",f"{res['memory_mb']}MB/{res['cpus']}cpu/pids {res['pids_limit']}")
    # signals
    sig=payload.get("signals")
    if not isinstance(sig,dict): add("signal_handling","unknown","signal handling not declared")
    else:
        problems=[]
        if sig.get("entrypoint_exec_form") is not True and sig.get("init_process") is not True:
            problems.append("PID 1 must exec the server or use an init process so SIGTERM is delivered")
        if str(sig.get("stop_signal","SIGTERM")).upper()!="SIGTERM": problems.append("stop_signal should be SIGTERM")
        grace=sig.get("stop_grace_seconds")
        if not isinstance(grace,(int,float)) or grace<config.min_stop_grace_seconds:
            problems.append(f"stop grace below {config.min_stop_grace_seconds}s")
        add("signal_handling","fail" if problems else "pass","; ".join(problems) or "SIGTERM via exec/init with grace period")
    # filesystem
    fs=payload.get("filesystem")
    if not isinstance(fs,dict): add("filesystem","unknown","filesystem policy not declared")
    else:
        problems=[]
        if fs.get("read_only_root") is not True:
            if strict: problems.append("strict environments require a read-only root filesystem")
            elif not fs.get("writable_paths"): problems.append("writable root without declared writable paths")
        for p in fs.get("writable_paths") or []:
            if p in ("/","/app","/usr","/etc"): problems.append(f"writable path too broad: {p}")
        if fs.get("read_only_root") is True and "/tmp" not in (fs.get("tmpfs_paths") or []):
            problems.append("read-only root needs tmpfs for /tmp")
        add("filesystem","fail" if problems else "pass","; ".join(problems) or "read-only root with declared writable/tmpfs paths")
    # security options
    sec=payload.get("security")
    if not isinstance(sec,dict): add("security_options","unknown","security options not declared")
    else:
        problems=[]
        if sec.get("privileged") is True: problems.append("privileged container")
        caps=[str(c).upper() for c in sec.get("cap_drop") or []]
        if "ALL" not in caps: problems.append("cap_drop must include ALL")
        if sec.get("no_new_privileges") is not True: problems.append("no-new-privileges not set")
        if sec.get("secrets_baked_in_image") is True: problems.append("secrets baked into image")
        add("security_options","fail" if problems else "pass","; ".join(problems) or "cap_drop ALL, no-new-privileges, unprivileged")
    # image
    img=payload.get("image")
    if not isinstance(img,dict): add("image","unknown","image not declared")
    else:
        problems=[]
        base=str(img.get("base",""))
        if not base: problems.append("base image not declared")
        elif base.endswith(":latest") or (":" not in base.rsplit("/",1)[-1] and "@sha256:" not in base):
            problems.append("base image must be pinned by tag or digest, not latest/implicit")
        port=img.get("exposed_port")
        if isinstance(port,int) and port<1024: problems.append("exposed port is privileged (<1024)")
        if img.get("dockerignore_present") is not True: problems.append(".dockerignore not present/declared")
        if img.get("multi_stage") is not True and strict: problems.append("strict environments expect a multi-stage build")
        add("image","fail" if problems else "pass","; ".join(problems) or f"pinned base {base}")
    return f

def verdict(findings):
    statuses={x["status"] for x in findings}
    if "fail" in statuses: return "non_compliant"
    if "unknown" in statuses: return "insufficient data"
    return "compliant"

def analyze_dockerfile(text):
    """Static findings from Dockerfile text (declared input, no daemon)."""
    findings=[]
    def add(check,ok,detail): findings.append({"check":check,"status":"pass" if ok else "fail","detail":detail})
    users=re.findall(r"(?im)^USER\s+(\S+)",text)
    add("dockerfile_non_root_user", bool(users) and users[-1].split(":")[0] not in ("root","0"),
        f"USER {users[-1]}" if users else "no USER instruction (runs as root)")
    add("dockerfile_healthcheck", bool(re.search(r"(?im)^HEALTHCHECK",text)), "HEALTHCHECK present" if "HEALTHCHECK" in text else "no HEALTHCHECK")
    add("dockerfile_exec_entrypoint", bool(re.search(r'(?im)^ENTRYPOINT\s+\[',text)), "exec-form ENTRYPOINT" if re.search(r'(?im)^ENTRYPOINT\s+\[',text) else "ENTRYPOINT not in exec form (shell may swallow SIGTERM)")
    froms=re.findall(r"(?im)^FROM\s+(\S+)",text)
    pinned=all((":" in f.rsplit("/",1)[-1] and not f.endswith(":latest")) or "@sha256:" in f for f in froms) if froms else False
    add("dockerfile_pinned_base", pinned, "base images: "+(", ".join(froms) or "none"))
    add("dockerfile_multi_stage", len(froms)>=2, f"{len(froms)} stage(s)")
    add("dockerfile_no_secret_env", not re.search(r"(?im)^ENV\s+.*(KEY|TOKEN|SECRET|PASSWORD)\s*=",text),
        "no secret-like ENV assignment" )
    return findings

def analyze_compose(text):
    findings=[]
    def add(check,ok,detail): findings.append({"check":check,"status":"pass" if ok else "fail","detail":detail})
    add("compose_healthcheck","healthcheck:" in text,"healthcheck block present" if "healthcheck:" in text else "no healthcheck block")
    add("compose_resource_limits", bool(re.search(r"(mem_limit|memory:|cpus:|pids_limit)",text)),
        "resource limits declared" if re.search(r"(mem_limit|memory:|cpus:|pids_limit)",text) else "no memory/cpu/pids limits")
    add("compose_read_only", bool(re.search(r"(?m)^\s*read_only:\s*true",text)), "read_only root" if "read_only:" in text else "root filesystem writable")
    add("compose_cap_drop", "cap_drop" in text, "cap_drop declared" if "cap_drop" in text else "capabilities not dropped")
    add("compose_no_new_privileges", "no-new-privileges" in text, "no-new-privileges set" if "no-new-privileges" in text else "no-new-privileges missing")
    add("compose_not_privileged", not re.search(r"(?m)^\s*privileged:\s*true",text), "not privileged")
    add("compose_stop_grace", "stop_grace_period" in text, "stop_grace_period declared" if "stop_grace_period" in text else "no stop_grace_period (default may cut shutdown)")
    add("compose_restart_policy", "restart:" in text, "restart policy declared" if "restart:" in text else "no restart policy")
    return findings
