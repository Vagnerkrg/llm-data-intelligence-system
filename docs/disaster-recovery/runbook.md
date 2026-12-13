# Disaster Recovery Runbook (V1.32 #152)

Local/provider-neutral. Nenhuma operação destrutiva é automática.

## Backup
1. `POST /api/v1/dr/backup` com `source_dir` (execute scope).
2. Segredos são excluídos automaticamente; confira
   `excluded_secrets` no manifesto.
3. `POST /api/v1/dr/verify` confirma SHA-256 de cada arquivo.

## Restore (simulado primeiro)
1. `POST /api/v1/dr/restore/plan` — o que seria copiado e se o
   destino exige aprovação.
2. Restore simulado em diretório novo/vazio prova o backup sem
   tocar dados vivos.
3. Restore sobre dados existentes exige `approved: true`
   explícito e backup íntegro; sem isso é recusado.

## Game days
`POST /api/v1/dr/drill` com cenário (database_outage, api_outage,
data_corruption, provider_outage, accidental_deletion etc.),
backup e diretório scratch. O drill cronometra o restore
simulado e alimenta a medição de RTO.

## RPO/RTO
Declare metas em LLM_DR_RPO_TARGET_HOURS e
LLM_DR_RTO_TARGET_HOURS. Sem meta ou sem medição, dashboard e
relatórios mostram "insufficient data".

## Relatórios
GET /api/v1/dr/reports/{daily_backup|weekly_recovery|monthly_dr|
dr_test|business_continuity} e CLI `scripts/dr_report.py`.
