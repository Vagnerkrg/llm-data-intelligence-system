"""Tag/digest naming policy and declared-image validation (#124)."""
from __future__ import annotations
import re
from datetime import datetime,timezone
from .config import ENVIRONMENTS,MUTABLE_TAGS,SECRET_FIELD_HINTS

_REPO=re.compile(r"^[a-z0-9]+(?:[._-][a-z0-9]+)*(?:/[a-z0-9]+(?:[._-][a-z0-9]+)*)*$")
_TAG=re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$")
_SEMVER=re.compile(r"^v?\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$")
_COMMIT_TAG=re.compile(r"^sha-([0-9a-f]{7,40})$")
_DIGEST=re.compile(r"^sha256:[0-9a-f]{64}$")
_COMMIT=re.compile(r"^[0-9a-f]{7,40}$")

def classify_tag(tag):
    if not isinstance(tag,str) or not _TAG.match(tag): return "invalid"
    if tag in MUTABLE_TAGS: return "mutable"
    if _SEMVER.match(tag): return "release"
    if _COMMIT_TAG.match(tag): return "commit"
    return "custom"

def valid_repository(name):
    return isinstance(name,str) and bool(_REPO.match(name)) and ":" not in name

def valid_digest(digest):
    return isinstance(digest,str) and bool(_DIGEST.match(digest))

def parse_reference(reference):
    """Parse repo[:tag][@digest]; returns dict or None. No registry call."""
    if not isinstance(reference,str) or not reference.strip(): return None
    ref=reference.strip(); digest=None
    if "@" in ref:
        ref,digest=ref.split("@",1)
        if not valid_digest(digest): return None
    tag=None
    last=ref.rsplit("/",1)[-1]
    if ":" in last:
        ref,tag=ref.rsplit(":",1)
        if classify_tag(tag)=="invalid": return None
    if not valid_repository(ref): return None
    return {"repository":ref,"tag":tag,"digest":digest,
            "tag_kind":classify_tag(tag) if tag else None,
            "immutable":bool(digest) or classify_tag(tag) in ("release","commit")}

def reject_secret_fields(payload,path=""):
    if isinstance(payload,dict):
        for k,v in payload.items():
            if any(h in str(k).lower() for h in SECRET_FIELD_HINTS):
                raise ValueError(f"secret-like field rejected: {path}{k}")
            reject_secret_fields(v,f"{path}{k}.")
    elif isinstance(payload,list):
        for i,v in enumerate(payload): reject_secret_fields(v,f"{path}{i}.")

def _parse_dt(value):
    if not isinstance(value,str): return None
    try:
        dt=datetime.fromisoformat(value.replace("Z","+00:00"))
    except ValueError: return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

def validate_image(image,config,now=None):
    """Findings for one declared image record. Unknown stays unknown."""
    now=now or datetime.now(timezone.utc)
    findings=[]
    def add(code,severity,message): findings.append(
        {"code":code,"severity":severity,"message":message})
    repo=image.get("repository"); tag=image.get("tag"); digest=image.get("digest")
    if not valid_repository(repo):
        add("invalid_repository","blocker","repository name is missing or invalid")
    kind=classify_tag(tag) if tag else "invalid"
    if kind=="invalid":
        add("invalid_tag","blocker","tag is missing or invalid")
    if digest is not None and not valid_digest(digest):
        add("invalid_digest","blocker","digest must be sha256:<64 hex>")
    commit=image.get("commit_sha")
    if not (isinstance(commit,str) and _COMMIT.match(commit)):
        add("missing_commit","blocker","image is not traceable to a commit SHA")
    if kind=="commit" and isinstance(commit,str):
        tagged=_COMMIT_TAG.match(tag).group(1)
        if not commit.startswith(tagged):
            add("tag_commit_mismatch","blocker","sha- tag does not match commit_sha")
    if kind=="release" and image.get("version"):
        if str(image["version"]).lstrip("v")!=tag.lstrip("v"):
            add("tag_version_mismatch","blocker","release tag does not match version")
    scan=image.get("scan")
    if not isinstance(scan,dict):
        add("scan_not_declared","blocker",
            "no declared vulnerability scan; absence is unknown, not clean")
    else:
        if scan.get("secrets_found") is True:
            add("secrets_in_image","blocker","declared scan found secrets in image")
        for sev,limit in (("critical",config.max_critical_vulnerabilities),
                          ("high",config.max_high_vulnerabilities)):
            count=scan.get(sev)
            if count is None:
                add(f"{sev}_count_unknown","blocker",
                    f"declared scan has no {sev} count")
            elif not isinstance(count,int) or count<0:
                add(f"{sev}_count_invalid","blocker",f"{sev} count is invalid")
            elif count>limit:
                add(f"{sev}_vulnerabilities","blocker",
                    f"declared {sev} vulnerabilities {count} exceed limit {limit}")
        scanned=_parse_dt(scan.get("scanned_at"))
        if scanned is None:
            add("scan_date_unknown","blocker","scan has no declared scanned_at")
        elif (now-scanned).days>config.scan_max_age_days:
            add("scan_stale","blocker","declared scan is older than policy allows")
    envs=image.get("environments") or []
    for env in envs:
        if env not in ENVIRONMENTS:
            add("unknown_environment","blocker",f"unknown environment: {env}")
    if "production" in envs:
        if kind=="mutable":
            add("mutable_tag_in_production","blocker",
                "production must not use a mutable/ambiguous tag")
        if config.require_digest_in_production and not valid_digest(digest):
            add("digest_required_in_production","blocker",
                "production reference must be pinned by digest")
        if config.require_provenance_in_production:
            prov=image.get("provenance")
            if not (isinstance(prov,dict) and prov.get("builder")
                    and prov.get("source_ref")):
                add("provenance_missing","blocker",
                    "production image needs declared provenance (builder, source_ref)")
    return findings

def promotion_decision(image,target,config,now=None):
    """Same-digest promotion gate. Recommendation only; nothing moves."""
    if target not in ENVIRONMENTS:
        return {"decision":"blocked","target":target,
                "reasons":[f"unknown environment: {target}"]}
    probe=dict(image); probe["environments"]=[target]
    findings=validate_image(probe,config,now=now)
    blockers=[f["message"] for f in findings if f["severity"]=="blocker"]
    if target in ("staging","production") and not valid_digest(image.get("digest")):
        blockers.append("promotion to staging/production requires a digest")
    return {"decision":"blocked" if blockers else "allowed",
            "target":target,"digest":image.get("digest"),
            "reasons":blockers,
            "note":"decision only; no registry operation is performed"}
