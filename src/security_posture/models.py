"""Declared posture model and deterministic rule catalog (issue #148)."""
from __future__ import annotations
import hashlib, re
from datetime import datetime, timezone

CATEGORIES=("identity","network","storage","database","containers","api","secrets","configuration","dependencies")
ENVIRONMENTS=("development","testing","staging","production")
SEVERITIES=("critical","high","medium","low","info")
SEVERITY_WEIGHT={"critical":25,"high":10,"medium":4,"low":1,"info":0}
LIFECYCLE=("detected","triaged","assigned","remediation","validation","resolved","closed")
_SECRET_KEY=re.compile(r"(secret|password|passwd|token|api[_-]?key|private[_-]?key|credential)",re.I)
# Boolean declarations about secrets are posture facts; values are not.
_ALLOWED_SECRET_KEYS={"secret_in_plaintext","shared_secret","secret_rotation_overdue","secrets_managed_externally","default_credentials"}

def parse_time(value):
    if isinstance(value,datetime): dt=value
    elif isinstance(value,str) and value.strip():
        dt=datetime.fromisoformat(value.replace("Z","+00:00"))
    else: raise ValueError("timestamp required (ISO-8601)")
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

def reject_secrets(obj,path="payload"):
    if isinstance(obj,dict):
        for k,v in obj.items():
            if _SECRET_KEY.search(str(k)) and str(k) not in _ALLOWED_SECRET_KEYS:
                raise ValueError(f"secret-like field rejected at {path}.{k}; declare posture booleans only, never values")
            reject_secrets(v,f"{path}.{k}")
    elif isinstance(obj,list):
        for i,v in enumerate(obj): reject_secrets(v,f"{path}[{i}]")
    elif isinstance(obj,str) and re.search(r"(AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)",obj):
        raise ValueError(f"secret-looking value rejected at {path}")

def _req_str(d,key):
    v=d.get(key)
    if not isinstance(v,str) or not v.strip(): raise ValueError(f"{key} required")
    return v.strip()

def validate_snapshot(payload):
    if not isinstance(payload,dict): raise ValueError("snapshot must be an object")
    reject_secrets(payload)
    env=_req_str(payload,"environment")
    if env not in ENVIRONMENTS: raise ValueError(f"environment must be one of {ENVIRONMENTS}")
    resources=payload.get("resources")
    if not isinstance(resources,list) or not resources: raise ValueError("resources must be a non-empty list")
    seen=set(); out=[]
    for r in resources:
        if not isinstance(r,dict): raise ValueError("resource must be an object")
        rid=_req_str(r,"resource_id"); cat=_req_str(r,"category")
        if cat not in CATEGORIES: raise ValueError(f"category must be one of {CATEGORIES}")
        if rid in seen: raise ValueError(f"duplicate resource_id {rid}")
        seen.add(rid)
        attrs=r.get("attributes") or {}
        if not isinstance(attrs,dict): raise ValueError("attributes must be an object")
        out.append({"resource_id":rid,"category":cat,"kind":str(r.get("kind") or cat),
                    "owner":str(r.get("owner") or ""),"attributes":dict(attrs)})
    return {"snapshot_id":_req_str(payload,"snapshot_id"),"environment":env,
            "declared_by":_req_str(payload,"declared_by"),
            "captured_at":parse_time(payload.get("captured_at")).isoformat(),
            "resources":out}

# rule: (category, attribute, predicate-name, severity, title, remediation)
RULES=[
 ("identity","admin_without_mfa","true","critical","Administrator without MFA declared","Require MFA for every administrator identity."),
 ("identity","wildcard_permissions","true","high","Wildcard permissions declared","Replace wildcard grants with least-privilege scoped permissions."),
 ("identity","shared_account","true","medium","Shared account declared","Issue individual identities so actions stay attributable."),
 ("network","public_exposure","true","high","Public network exposure declared","Remove public exposure or document a reviewed edge-only exception."),
 ("network","open_admin_port","true","critical","Administrative port open declared","Restrict administrative ports to private, authenticated access."),
 ("network","tls_disabled","true","high","TLS disabled declared","Enable TLS for traffic in transit."),
 ("storage","public_access","true","critical","Public storage access declared","Make storage private by default."),
 ("storage","encryption_at_rest","false","high","Storage encryption at rest not declared enabled","Enable encryption at rest."),
 ("storage","versioning_enabled","false","low","Storage versioning not declared enabled","Enable versioning for recovery from overwrite/deletion."),
 ("database","public_endpoint","true","critical","Public database endpoint declared","Move the database to a private network segment."),
 ("database","encryption_at_rest","false","high","Database encryption at rest not declared enabled","Enable encryption at rest."),
 ("database","backups_enabled","false","medium","Database backups not declared enabled","Enable and test backups."),
 ("containers","runs_as_root","true","medium","Container runs as root declared","Run as a non-root user."),
 ("containers","privileged","true","critical","Privileged container declared","Remove privileged mode."),
 ("containers","image_pinned_by_digest","false","medium","Container image not pinned by digest","Pin images by immutable digest."),
 ("api","auth_enabled","false","critical","API authentication not declared enabled","Require authentication on the API."),
 ("api","rate_limit_enabled","false","medium","API rate limiting not declared enabled","Enable rate limiting."),
 ("api","tls_disabled","true","high","API TLS disabled declared","Serve the API over TLS."),
 ("api","verbose_errors","true","low","Verbose API errors declared","Return generic errors; log details server-side."),
 ("secrets","secret_in_plaintext","true","critical","Secret in plaintext declared (value not recorded)","Move the secret to a secret store and rotate it."),
 ("secrets","shared_secret","true","medium","Shared secret declared","Issue per-service secrets."),
 ("secrets","secret_rotation_overdue","true","high","Secret rotation overdue declared","Rotate the secret and set a rotation schedule."),
 ("configuration","debug_enabled","true","high","Debug mode enabled declared","Disable debug outside development."),
 ("configuration","default_credentials","true","critical","Default credentials declared","Replace default credentials immediately."),
 ("configuration","permissive_cors","true","medium","Permissive CORS declared","Restrict CORS to known origins."),
 ("dependencies","unpinned","true","medium","Unpinned dependency declared","Pin dependency versions."),
 ("dependencies","unsupported","true","high","Unsupported dependency declared","Upgrade to a supported release."),
]
_VULN_SEVERITY={"critical":"critical","high":"high","medium":"medium","low":"low"}

def evaluate_snapshot(snapshot, stale_access_key_days=90):
    """Deterministic findings from declared attributes only."""
    findings=[]
    for r in snapshot["resources"]:
        attrs=r["attributes"]
        for cat,attr,pred,sev,title,rem in RULES:
            if cat!=r["category"] or attr not in attrs: continue
            hit=(attrs[attr] is True) if pred=="true" else (attrs[attr] is False)
            if not hit: continue
            if attr=="debug_enabled" and snapshot["environment"]=="development": continue
            findings.append(_finding(snapshot,r,f"{cat}.{attr}",sev,title,rem))
        if r["category"]=="identity":
            days=attrs.get("access_key_age_days")
            if isinstance(days,(int,float)) and days>stale_access_key_days:
                findings.append(_finding(snapshot,r,"identity.stale_access_key","high",
                    f"Access key older than {stale_access_key_days} days declared","Rotate or remove the stale access key."))
        vuln=attrs.get("known_vulnerability_severity")
        if isinstance(vuln,str) and vuln.lower() in _VULN_SEVERITY and r["category"] in ("dependencies","containers"):
            findings.append(_finding(snapshot,r,f"{r['category']}.known_vulnerability",
                _VULN_SEVERITY[vuln.lower()],
                f"Known {vuln.lower()} vulnerability declared by the reporter (not independently scanned)",
                "Upgrade or replace the affected component, then re-declare posture."))
    return findings

def _finding(snapshot,resource,rule,severity,title,remediation):
    raw=f"{snapshot['environment']}|{resource['resource_id']}|{rule}"
    fid="SP-"+hashlib.sha256(raw.encode()).hexdigest()[:12]
    return {"finding_id":fid,"rule":rule,"category":resource["category"],
            "severity":severity,"title":title,"resource_id":resource["resource_id"],
            "environment":snapshot["environment"],"owner":resource.get("owner") or "",
            "remediation":remediation,"status":"detected",
            "detected_at":snapshot["captured_at"],"snapshot_id":snapshot["snapshot_id"],
            "due_date":None,"resolved_at":None,"exception":None}
