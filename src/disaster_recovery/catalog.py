"""Cloud Disaster Recovery & Business Continuity (#143).

Catalogo declarado/auditavel, local/gratis (sem multi-regiao paga,
sem gasto/conta nova): RTO/RPO por servico critico, backup
criptografado/isolado/verificado com retencao e inventario,
restore na ordem com dependencias (full/parcial/point-in-time
quando aplicavel), validacao de integridade por checksum,
failover/failback/traffic/DNS/app/database/storage com aprovacao
explicita, ambiente de recuperacao observavel, runbooks por tipo,
testes backup/restore/failover/failback/integridade/app/infra/
seguranca/performance sem comprometer production, metricas
RTO/RPO/duracao/taxas/perda/downtime, segredo rejeitado,
insufficient_data sem dado. Segredos nunca em backup.
"""
from __future__ import annotations
LIFECYCLE=("disaster","detection","classification","dr_activation","failover_recovery","infrastructure_restore","data_restore","application_restore","health_validation","data_integrity_validation","observability_validation","traffic_restoration","service_recovered","failback_planning","failback","post_recovery_review")
RUNBOOKS=("database","storage","application","infrastructure","region_failure","security","data_corruption","accidental_deletion","failover","failback")
RESTORE_KINDS=("full","partial","point_in_time","cross_region")
TEST_KINDS=("backup","restore","failover","failback","data_integrity","region_recovery","application_recovery","infrastructure_recovery","security_recovery","performance_recovery")
FORBIDDEN=("senha","password","secret","token=","api_key")
class DisasterRecovery:
    def __init__(self,rto_minutes=None,rpo_minutes=None):
        self.rto=rto_minutes; self.rpo=rpo_minutes
        self.backups=[]; self.audit=[]; self.tests=[]
    def _secret(self,t): return any(k in str(t).lower() for k in FORBIDDEN)
    def objectives(self):
        if not self.rto or not self.rpo or self.rto<=0 or self.rpo<=0:
            return {"status":"insufficient_data"}
        return {"rto_minutes":self.rto,"rpo_minutes":self.rpo,
                "compatible_with_requirements":"declared_by_owner"}
    def register_backup(self,kind=None,encrypted=False,isolated=False,verified=False,retention_days=None,checksum=None,evidence=""):
        if kind not in ("database","storage","application_state","configuration","infrastructure_state","artifact"):
            return {"status":"insufficient_data"}
        if self._secret(evidence): return {"status":"rejected_secret"}
        if not encrypted or not isolated or not checksum:
            return {"status":"rejected_unprotected_backup"}
        if not retention_days or retention_days<=0: return {"status":"insufficient_data"}
        rec={"kind":kind,"encrypted":True,"isolated":True,"verified":bool(verified),
             "retention_days":retention_days,"checksum":checksum}
        self.backups.append(rec)
        return {"backups":len(self.backups),"verified":sum(b["verified"] for b in self.backups)}
    def restore_plan(self,kind=None,dependencies=(),checksum_ok=None,approved=False):
        if kind not in RESTORE_KINDS: return {"status":"insufficient_data"}
        if kind=="cross_region":
            return {"decision":"denied","reason":"paid_multi_region_out_of_scope_without_owner_approval"}
        if checksum_ok is not True:
            return {"decision":"blocked","reason":"data_integrity_validation_required"}
        if not approved:
            return {"decision":"blocked","reason":"owner_approval_required"}
        order=["infrastructure","configuration","data","application","health_validation","data_integrity_validation","observability_validation","traffic_restoration"]
        entry={"kind":kind,"order":order,"dependencies":list(dependencies),"auditable":True}
        self.audit.append(entry); return entry
    def failover(self,target=None,approved=False,health_ok=None):
        if target not in ("traffic","dns","application","database","storage","failback"):
            return {"status":"insufficient_data"}
        if not approved: return {"decision":"blocked","reason":"owner_approval_required"}
        if health_ok is not True: return {"decision":"blocked","reason":"recovery_health_check_required"}
        entry={"target":target,"decision":"allowed","auditable":True,"validate_after":True}
        self.audit.append(entry); return entry
    def record_test(self,kind=None,passed=None,duration_minutes=None,data_loss_minutes=None,downtime_minutes=None,compromises_production=False):
        if kind not in TEST_KINDS or passed is None: return {"status":"insufficient_data"}
        if compromises_production:
            return {"decision":"denied","reason":"dr_testing_must_not_compromise_production"}
        rec={"kind":kind,"passed":bool(passed),"duration_minutes":duration_minutes,
             "data_loss_minutes":data_loss_minutes,"downtime_minutes":downtime_minutes}
        self.tests.append(rec); return {"tests":len(self.tests)}
    def metrics(self):
        if not self.tests and not self.backups: return {"status":"insufficient_data"}
        def rate(kind):
            rows=[t for t in self.tests if t["kind"]==kind]
            return (sum(t["passed"] for t in rows)/len(rows)) if rows else None
        durations=[t["duration_minutes"] for t in self.tests if t["duration_minutes"] is not None]
        losses=[t["data_loss_minutes"] for t in self.tests if t["data_loss_minutes"] is not None]
        downs=[t["downtime_minutes"] for t in self.tests if t["downtime_minutes"] is not None]
        return {"rto_minutes":self.rto,"rpo_minutes":self.rpo,
                "recovery_duration_minutes":max(durations) if durations else None,
                "backup_success_rate":rate("backup"),"restore_success_rate":rate("restore"),
                "failover_success_rate":rate("failover"),
                "recovery_validation_rate":(sum(t["passed"] for t in self.tests)/len(self.tests)) if self.tests else None,
                "data_loss_minutes":max(losses) if losses else None,
                "service_downtime_minutes":max(downs) if downs else None,
                "rto_met":(max(downs)<=self.rto) if downs and self.rto else None,
                "rpo_met":(max(losses)<=self.rpo) if losses and self.rpo else None}
    def artifact(self):
        return {"catalog":"disaster_recovery","lifecycle":list(LIFECYCLE),
                "runbooks":list(RUNBOOKS),"restore_kinds":list(RESTORE_KINDS),
                "test_kinds":list(TEST_KINDS),"backups":len(self.backups),
                "tests":len(self.tests),"audit_entries":len(self.audit),
                "secrets_in_artifact":False,"paid_multi_region":False}
