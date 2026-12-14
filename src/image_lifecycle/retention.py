"""Retention/cleanup planning and rollback candidates (#124).

Planning only: this module never deletes, untags or contacts a
registry. Unknown age or status goes to review, never to deletion.
"""
from __future__ import annotations
from datetime import datetime,timezone
from .policy import _parse_dt,classify_tag

def retention_plan(images,config,now=None):
    now=now or datetime.now(timezone.utc)
    if not images:
        return {"status":"insufficient data","keep":[],"delete_candidates":[],
                "review":[],"note":"no declared images"}
    by_repo={}
    for img in images: by_repo.setdefault(img.get("repository"),[]).append(img)
    keep,delete,review=[],[],[]
    for repo,items in by_repo.items():
        dated=sorted(items,key=lambda i:_parse_dt(i.get("built_at"))
                     or datetime.min.replace(tzinfo=timezone.utc),reverse=True)
        protected_ids={id(i) for i in dated[:config.min_keep_per_repository]}
        for img in items:
            ref={"repository":repo,"tag":img.get("tag"),
                 "digest":img.get("digest")}
            envs=img.get("environments") or []
            kind=classify_tag(img.get("tag") or "")
            built=_parse_dt(img.get("built_at"))
            if img.get("deprecated") is True and "production" not in envs:
                delete.append({**ref,"reason":"declared deprecated"})
            elif "production" in envs or kind=="release" or id(img) in protected_ids:
                keep.append({**ref,"reason":"protected (production/release/recent)"})
            elif built is None:
                review.append({**ref,"reason":"built_at not declared; age unknown"})
            else:
                env=envs[0] if envs else "development"
                age=(now-built).days
                if age>config.retention_days(env):
                    delete.append({**ref,"reason":
                        f"age {age}d exceeds {env} retention "
                        f"{config.retention_days(env)}d"})
                else:
                    keep.append({**ref,"reason":f"within {env} retention"})
    return {"status":"planned","keep":keep,"delete_candidates":delete,
            "review":review,
            "note":"plan only; deletion requires human approval and is "
                   "never executed here"}

def rollback_candidates(images,repository):
    """Declared production images for a repo, newest first.

    Only images declared healthy are candidates; health is never
    assumed from absence of data.
    """
    cands=[i for i in images if i.get("repository")==repository
           and "production" in (i.get("environments") or [])
           and i.get("healthy") is True and i.get("digest")]
    cands.sort(key=lambda i:_parse_dt(i.get("built_at"))
               or datetime.min.replace(tzinfo=timezone.utc),reverse=True)
    if not cands:
        return {"status":"insufficient data","repository":repository,
                "candidates":[],
                "note":"no declared healthy production image"}
    return {"status":"ok","repository":repository,
            "candidates":[{"tag":i.get("tag"),"digest":i.get("digest"),
                           "commit_sha":i.get("commit_sha"),
                           "built_at":i.get("built_at")} for i in cands],
            "note":"candidates only; rollback is a human-approved operation"}
