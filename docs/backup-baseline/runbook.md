# Runbook — Backup/Recovery Baseline (#128)

1. Classifique as 12 classes com dono (`POST /classifications`).
2. Declare política por classe critical/recoverable (`POST /policies`):
   frequência ≤ RPO, retenção, RTO, storage, criptografia e acesso.
3. Registre cada backup com manifesto sha256 e verificação
   (`POST /backups`); backup sem verificação não conta como válido e
   backup com segredos bloqueia o baseline.
4. Execute restore tests em ambiente controlado e registre o resultado
   (`POST /restore-tests`); teste vencido ou falho bloqueia.
5. Declare a ordem de recuperação com dependências/checkpoints
   (`POST /recovery-plan`): dados críticos → configuração → versão
   conhecida → health checks → validação de dados/execução cognitiva.
6. Confira `GET /evaluate` ou a CLI; resolva blockers antes de declarar
   o baseline pronto. Emergência: siga a ordem declarada, nunca restaure
   sobre dados existentes sem aprovação, e preserve `execution_id`.

