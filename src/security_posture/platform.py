"""Declared security posture facade (issue #148).

Evaluates declared snapshots, tracks finding lifecycle, exceptions,
drift and a deployment security gate. It performs no external scan and
its score describes declared posture only -- never absolute security.
"""
from __future__ import annotations
from datetime import datetime, timedelta, timezone
from .config import SecurityPostureConfig
from .models import (CATEGORIES, LIFECYCLE, SEVERITY_WEIGHT, evaluate_snapshot,
                     parse_time, reject_secrets, validate_snapshot)
from .store import SecurityPostureStore

DISCLAIMER=("Declared-posture assessment only: no external scan was performed "
            "and a high score does not prove the system is secure.")
_NEXT={LIFECYCLE[i]:LIFECYCLE[i+1] for i in range(len(LIFECYCLE)-1)}

class SecurityPosturePlatform:
    def __init__(self,config=None,store=None,now=None):
        self.config=config or SecurityPostureConfig.from_env()
        self.store=store or SecurityPostureStore(self.config.store_path)
        self._now=now
        self.snapshots={}; self.findings={}; self.exceptions={}
        for rec in self.store.load(): self._apply(rec,record=False)
    def now(self):
        return self._now() if callable(self._now) else (self._now or datetime.now(timezone.utc))
    # -- recording -----------------------------------------------------
    def _apply(self,rec,record=True):
        kind=rec.get("kind")
        if kind=="snapshot":
            snap=rec["snapshot"]; self.snapshots[snap["snapshot_id"]]=snap
            for f in evaluate_snapshot(snap,self.config.stale_access_key_days):
                cur=self.findings.get(f["finding_id"])
                if cur is None: self.findings[f["finding_id"]]=f
                elif cur["status"] in ("resolved","closed"):
                    cur.update(status="detected",resolved_at=None,
                               detected_at=f["detected_at"],snapshot_id=f["snapshot_id"],
                               reopened=True)
        elif kind=="transition":
            f=self.findings.get(rec["finding_id"])
            if f: f.update(rec["changes"])
        elif kind=="exception":
            self.exceptions[rec["exception"]["finding_id"]]=rec["exception"]
        if record: self.store.append(rec)
    def record_snapshot(self,payload):
        snap=validate_snapshot(payload)
        if snap["snapshot_id"] in self.snapshots:
            raise ValueError("snapshot_id already recorded")
        self._apply({"kind":"snapshot","snapshot":snap})
        found=[f for f in self.findings.values() if f["snapshot_id"]==snap["snapshot_id"]
               and f["status"] not in ("resolved","closed")]
        return {"snapshot_id":snap["snapshot_id"],"environment":snap["environment"],
                "resources":len(snap["resources"]),
                "categories_declared":sorted({r["category"] for r in snap["resources"]}),
                "open_findings_from_snapshot":len(found),"disclaimer":DISCLAIMER}
    def transition(self,finding_id,to_status,actor="",owner=None,due_date=None,
                   validation_snapshot_id=None):
        f=self.findings.get(finding_id)
        if f is None: raise ValueError("unknown finding_id")
        if to_status not in LIFECYCLE: raise ValueError(f"status must be one of {LIFECYCLE}")
        if _NEXT.get(f["status"])!=to_status:
            raise ValueError(f"lifecycle is sequential: {f['status']} -> {_NEXT.get(f['status'])} only")
        changes={"status":to_status}
        if owner: changes["owner"]=owner
        if due_date: changes["due_date"]=parse_time(due_date).isoformat()
        if to_status=="assigned" and not (owner or f.get("owner")):
            raise ValueError("assigned requires an owner")
        if to_status=="resolved":
            snap=self.snapshots.get(validation_snapshot_id or "")
            if snap is None: raise ValueError("resolved requires a validation_snapshot_id")
            if parse_time(snap["captured_at"])<=parse_time(f["detected_at"]):
                raise ValueError("validation snapshot must be newer than detection")
            still={x["finding_id"] for x in evaluate_snapshot(snap,self.config.stale_access_key_days)}
            if finding_id in still:
                raise ValueError("finding still present in validation snapshot; not resolved")
            changes["resolved_at"]=self.now().isoformat()
            changes["validation_snapshot_id"]=snap["snapshot_id"]
        self._apply({"kind":"transition","finding_id":finding_id,"actor":actor,
                     "at":self.now().isoformat(),"changes":changes})
        return dict(self.findings[finding_id])
    def record_exception(self,payload):
        if not isinstance(payload,dict): raise ValueError("exception must be an object")
        reject_secrets(payload)
        fid=payload.get("finding_id")
        if fid not in self.findings: raise ValueError("unknown finding_id")
        for key in ("reason","compensating_controls","owner","approver","expires_at"):
            if not str(payload.get(key) or "").strip(): raise ValueError(f"{key} required")
        if payload["approver"]==payload["owner"]:
            raise ValueError("approver must differ from owner (risk acceptance needs independence)")
        expires=parse_time(payload["expires_at"]); now=self.now()
        if expires<=now: raise ValueError("exception already expired")
        if expires-now>timedelta(days=self.config.max_exception_days):
            raise ValueError(f"exception exceeds {self.config.max_exception_days} days")
        exc={"finding_id":fid,"reason":payload["reason"],
             "compensating_controls":payload["compensating_controls"],
             "owner":payload["owner"],"approver":payload["approver"],
             "expires_at":expires.isoformat(),"recorded_at":now.isoformat()}
        self._apply({"kind":"exception","exception":exc})
        return dict(exc)
    # -- assessment ----------------------------------------------------
    def _latest(self,environment=None):
        snaps=[s for s in self.snapshots.values()
               if environment is None or s["environment"]==environment]
        return max(snaps,key=lambda s:parse_time(s["captured_at"]),default=None)
    def _exception_active(self,fid):
        exc=self.exceptions.get(fid)
        return bool(exc and parse_time(exc["expires_at"])>self.now())
    def _open(self,environment=None):
        return [f for f in self.findings.values()
                if f["status"] not in ("resolved","closed")
                and (environment is None or f["environment"]==environment)]
    def assessment(self,environment="production"):
        snap=self._latest(environment)
        if snap is None:
            return {"environment":environment,"status":"insufficient data",
                    "reason":"no declared posture snapshot","score":None,
                    "category_scores":{},"disclaimer":DISCLAIMER}
        age_h=(self.now()-parse_time(snap["captured_at"])).total_seconds()/3600
        declared={r["category"] for r in snap["resources"]}
        coverage=len(declared)/len(CATEGORIES)
        open_f=self._open(environment)
        scores={}
        for cat in sorted(declared):
            penalty=sum(SEVERITY_WEIGHT[f["severity"]] for f in open_f
                        if f["category"]==cat and not self._exception_active(f["finding_id"]))
            scores[cat]=max(0,100-penalty)
        stale=age_h>self.config.max_snapshot_age_hours
        thin=coverage<self.config.min_category_coverage_ratio
        status="insufficient data" if (stale or thin) else "assessed"
        return {"environment":environment,"status":status,
                "reason":("snapshot stale" if stale else
                          "category coverage below minimum" if thin else "declared posture evaluated"),
                "snapshot_id":snap["snapshot_id"],"snapshot_age_hours":round(age_h,2),
                "category_coverage_ratio":round(coverage,3),
                "categories_declared":sorted(declared),
                "categories_missing":sorted(set(CATEGORIES)-declared),
                "score":(round(sum(scores.values())/len(scores),1) if scores and status=="assessed" else None),
                "category_scores":scores,"disclaimer":DISCLAIMER}
    def dashboard(self,environment="production"):
        open_f=self._open(environment)
        by_sev={s:sum(1 for f in open_f if f["severity"]==s)
                for s in ("critical","high","medium","low","info")}
        def count(cat=None,rule_part=None):
            return sum(1 for f in open_f if (cat is None or f["category"]==cat)
                       and (rule_part is None or rule_part in f["rule"]))
        return {"assessment":self.assessment(environment),
                "open_findings":len(open_f),"by_severity":by_sev,
                "resolved_findings":sum(1 for f in self.findings.values()
                    if f["environment"]==environment and f["status"] in ("resolved","closed")),
                "active_exceptions":sum(1 for f in open_f if self._exception_active(f["finding_id"])),
                "vulnerable_dependencies":count("dependencies","known_vulnerability"),
                "exposed_resources":count(rule_part="public"),
                "secret_findings":count("secrets"),"container_findings":count("containers"),
                "configuration_violations":count("configuration"),
                "overdue_findings":sum(1 for f in open_f if f.get("due_date")
                    and parse_time(f["due_date"])<self.now()),
                "disclaimer":DISCLAIMER}
    def gate(self,environment="production"):
        a=self.assessment(environment)
        if a["status"]!="assessed":
            return {"environment":environment,"decision":"insufficient data",
                    "blocked":True,"reason":a["reason"],"disclaimer":DISCLAIMER}
        blocking=[]
        for f in self._open(environment):
            if self._exception_active(f["finding_id"]): continue
            if f["severity"]=="critical": blocking.append(f["finding_id"])
            elif (f["severity"]=="high" and environment=="production"
                  and self.config.block_high_in_production): blocking.append(f["finding_id"])
        return {"environment":environment,
                "decision":"block" if blocking else "allow",
                "blocked":bool(blocking),"blocking_findings":sorted(blocking),
                "score":a["score"],"disclaimer":DISCLAIMER}
    def drift(self,environment="production"):
        snaps=sorted((s for s in self.snapshots.values() if s["environment"]==environment),
                     key=lambda s:parse_time(s["captured_at"]))
        if len(snaps)<2:
            return {"environment":environment,"status":"insufficient data",
                    "reason":"need two declared snapshots to compare"}
        old,new=snaps[-2],snaps[-1]
        old_r={r["resource_id"]:r for r in old["resources"]}
        new_r={r["resource_id"]:r for r in new["resources"]}
        changed=[]
        for rid in sorted(set(old_r)&set(new_r)):
            diffs={k:{"from":old_r[rid]["attributes"].get(k),"to":new_r[rid]["attributes"].get(k)}
                   for k in sorted(set(old_r[rid]["attributes"])|set(new_r[rid]["attributes"]))
                   if old_r[rid]["attributes"].get(k)!=new_r[rid]["attributes"].get(k)}
            if diffs: changed.append({"resource_id":rid,"category":new_r[rid]["category"],
                                      "attribute_changes":diffs})
        old_f={f["finding_id"] for f in evaluate_snapshot(old,self.config.stale_access_key_days)}
        new_f={f["finding_id"] for f in evaluate_snapshot(new,self.config.stale_access_key_days)}
        return {"environment":environment,"status":"compared",
                "from_snapshot":old["snapshot_id"],"to_snapshot":new["snapshot_id"],
                "resources_added":sorted(set(new_r)-set(old_r)),
                "resources_removed":sorted(set(old_r)-set(new_r)),
                "resources_changed":changed,
                "new_findings":sorted(new_f-old_f),
                "findings_no_longer_declared":sorted(old_f-new_f),
                "disclaimer":DISCLAIMER}
    def catalog(self):
        return {"categories":list(CATEGORIES),"environments":list(("development","testing","staging","production")),
                "lifecycle":list(LIFECYCLE),"disclaimer":DISCLAIMER}
    def findings_list(self,environment=None):
        return {"findings":[dict(f,exception_active=self._exception_active(f["finding_id"]))
                            for f in sorted(self.findings.values(),key=lambda x:x["finding_id"])
                            if environment is None or f["environment"]==environment],
                "disclaimer":DISCLAIMER}
