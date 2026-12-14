"""Baseline de Backup/Recovery/DR (issue #128).

Escopo distinto dos stagings existentes: #152 executa backup local com
manifesto, #143 valida objetivos por cenário, #134 desenha persistência.
Aqui é o *baseline*: classificação das 12 classes da issue, política por
classe, evidência declarada de backup verificado + restore test, ordem de
recuperação e gate fail-closed. Nada é copiado, restaurado ou apagado;
RPO/RTO/frequência só existem quando declarados pelo operador.
"""
from __future__ import annotations
from datetime import datetime, timezone
from .config import DATA_CLASSES, STORAGE_KINDS, TIERS, BackupBaselineConfig
from .models import parse_ts, positive_number, reject_secret_fields, require, valid_sha256
from .store import BackupBaselineStore

class BackupBaselinePlatform:
    def __init__(self, config=None, store=None, now=None):
        self.config = config or BackupBaselineConfig.from_env()
        self.store = store if store is not None else BackupBaselineStore(self.config.store_path)
        self._now = now  # callable opcional p/ testes
        self.classifications = {}   # data_class -> {tier, owner, declared_by}
        self.policies = {}          # data_class -> policy dict
        self.backups = []           # registros declarados
        self.restore_tests = []
        self.recovery_plan = None
        for record in self.store.load():
            self._apply(record["kind"], record["payload"], persist=False)

    # -- infra ---------------------------------------------------------
    def _clock(self):
        return self._now() if self._now else datetime.now(timezone.utc)

    def _apply(self, kind, payload, persist=True):
        reject_secret_fields(payload)
        handler = {"classification": self._classify, "policy": self._policy,
                   "backup": self._backup, "restore_test": self._restore_test,
                   "recovery_plan": self._plan}[kind]
        result = handler(payload)
        if persist:
            self.store.append(kind, payload)
        return result

    @staticmethod
    def _data_class(payload):
        dc = require(payload, "data_class")
        if dc not in DATA_CLASSES:
            raise ValueError(f"unknown data_class: {dc}")
        return dc

    # -- declarações ---------------------------------------------------
    def classify(self, payload): return self._apply("classification", payload)
    def declare_policy(self, payload): return self._apply("policy", payload)
    def record_backup(self, payload): return self._apply("backup", payload)
    def record_restore_test(self, payload): return self._apply("restore_test", payload)
    def declare_recovery_plan(self, payload): return self._apply("recovery_plan", payload)

    def _classify(self, p):
        dc, tier = self._data_class(p), require(p, "tier")
        if tier not in TIERS:
            raise ValueError(f"tier must be one of {TIERS}")
        entry = {"data_class": dc, "tier": tier,
                 "owner": require(p, "owner"),
                 "declared_by": require(p, "declared_by")}
        self.classifications[dc] = entry
        return dict(entry)

    def _policy(self, p):
        dc = self._data_class(p)
        storage = require(p, "storage_kind")
        if storage not in STORAGE_KINDS:
            raise ValueError(f"storage_kind must be one of {STORAGE_KINDS}")
        policy = {
            "data_class": dc,
            "frequency_hours": positive_number(p, "frequency_hours"),
            "retention_days": positive_number(p, "retention_days"),
            "rpo_hours": positive_number(p, "rpo_hours"),
            "rto_hours": positive_number(p, "rto_hours"),
            "storage_kind": storage,
            "encryption_declared": bool(p.get("encryption_declared")),
            "access_control_declared": bool(p.get("access_control_declared")),
            "lifecycle_declared": bool(p.get("lifecycle_declared")),
            "declared_by": require(p, "declared_by"),
        }
        self.policies[dc] = policy
        return dict(policy)

    def _backup(self, p):
        dc = self._data_class(p)
        if not valid_sha256(p.get("manifest_sha256")):
            raise ValueError("manifest_sha256 must be a 64-char hex sha256")
        entry = {"data_class": dc,
                 "created_at": parse_ts(require(p, "created_at"), "created_at").isoformat(),
                 "manifest_sha256": p["manifest_sha256"].strip().lower(),
                 "verified": bool(p.get("verified")),
                 "contains_secrets": bool(p.get("contains_secrets")),
                 "declared_by": require(p, "declared_by")}
        if entry["verified"]:
            entry["verified_at"] = parse_ts(
                require(p, "verified_at"), "verified_at").isoformat()
        self.backups.append(entry)
        return dict(entry)

    def _restore_test(self, p):
        dc = self._data_class(p)
        result = require(p, "result")
        if result not in ("pass", "fail"):
            raise ValueError("result must be pass or fail")
        entry = {"data_class": dc,
                 "tested_at": parse_ts(require(p, "tested_at"), "tested_at").isoformat(),
                 "result": result,
                 "data_consistency": p.get("data_consistency"),
                 "execution_id_correlation_preserved":
                     p.get("execution_id_correlation_preserved"),
                 "declared_by": require(p, "declared_by")}
        if entry["data_consistency"] not in (None, "pass", "fail"):
            raise ValueError("data_consistency must be pass, fail or omitted")
        self.restore_tests.append(entry)
        return dict(entry)

    def _plan(self, p):
        steps = require(p, "steps")
        if not isinstance(steps, list) or not steps:
            raise ValueError("steps must be a non-empty list")
        seen, normalized = set(), []
        for step in steps:
            name = require(step, "name")
            if name in seen:
                raise ValueError(f"duplicate recovery step: {name}")
            deps = step.get("depends_on") or []
            for dep in deps:
                if dep not in seen:
                    raise ValueError(
                        f"step {name} depends on {dep} which is not earlier "
                        "in the recovery order")
            seen.add(name)
            normalized.append({"name": name, "depends_on": list(deps),
                               "checkpoint": bool(step.get("checkpoint"))})
        self.recovery_plan = {"steps": normalized,
                              "declared_by": require(p, "declared_by")}
        return {"steps": normalized}

    # -- avaliação -----------------------------------------------------
    def _latest_backup(self, dc):
        items = [b for b in self.backups if b["data_class"] == dc]
        return max(items, key=lambda b: b["created_at"]) if items else None

    def _latest_restore_test(self, dc):
        items = [t for t in self.restore_tests if t["data_class"] == dc]
        return max(items, key=lambda t: t["tested_at"]) if items else None

    def evaluate(self):
        now = self._clock()
        if not self.classifications:
            return {"status": "insufficient data", "baseline_ready": False,
                    "blockers": ["no data classification declared"],
                    "classes": {}, "cost_usd": 0.0}
        blockers, classes = [], {}
        for dc in DATA_CLASSES:
            cls = self.classifications.get(dc)
            if cls is None:
                blockers.append(f"{dc}: not classified")
                classes[dc] = {"status": "insufficient data"}
                continue
            tier, issues = cls["tier"], []
            policy = self.policies.get(dc)
            if tier == "temporary":
                if policy is not None:
                    issues.append("temporary data has a backup policy "
                                  "(unnecessary backup)")
            else:
                if policy is None:
                    issues.append("no backup policy declared")
                else:
                    if policy["frequency_hours"] > policy["rpo_hours"]:
                        issues.append("backup frequency exceeds declared RPO")
                    if tier == "critical":
                        if not policy["encryption_declared"]:
                            issues.append("critical data without declared encryption")
                        if not policy["access_control_declared"]:
                            issues.append("critical data without declared access control")
                    if not policy["lifecycle_declared"]:
                        issues.append("backup lifecycle not declared")
                backup = self._latest_backup(dc)
                if backup is None:
                    issues.append("no backup record declared")
                else:
                    if backup["contains_secrets"]:
                        issues.append("backup declared as containing secrets")
                    if not backup["verified"]:
                        issues.append("latest backup not verified "
                                      "(created != valid)")
                    elif policy is not None:
                        age_h = (now - parse_ts(backup["created_at"],
                                                "created_at")).total_seconds() / 3600
                        if age_h > policy["frequency_hours"] * self.config.backup_stale_factor:
                            issues.append("latest verified backup is stale "
                                          "vs declared frequency")
                test = self._latest_restore_test(dc)
                if test is None:
                    issues.append("no restore test declared (mandatory)")
                elif test["result"] != "pass":
                    issues.append("latest restore test failed")
                else:
                    age_d = (now - parse_ts(test["tested_at"],
                                            "tested_at")).total_seconds() / 86400
                    if age_d > self.config.restore_test_max_age_days:
                        issues.append("restore test is stale")
                    if test["data_consistency"] == "fail":
                        issues.append("data consistency check failed")
            classes[dc] = {"tier": tier,
                           "status": "blocked" if issues else "ok",
                           "issues": issues}
            blockers.extend(f"{dc}: {i}" for i in issues)
        if self.recovery_plan is None:
            blockers.append("recovery order/plan not declared")
        ready = not blockers
        return {"status": "ready" if ready else "not_ready",
                "baseline_ready": ready, "blockers": blockers,
                "classes": classes,
                "recovery_plan_declared": self.recovery_plan is not None,
                "cost_usd": 0.0}

    def dashboard(self):
        ev = self.evaluate()
        return {"status": ev["status"], "baseline_ready": ev["baseline_ready"],
                "classified": len(self.classifications),
                "total_classes": len(DATA_CLASSES),
                "policies": len(self.policies),
                "backup_records": len(self.backups),
                "restore_tests": len(self.restore_tests),
                "blockers": ev["blockers"], "cost_usd": 0.0}
