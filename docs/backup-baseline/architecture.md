# Backup, Recovery & DR Baseline (#128)

Camada declarada em `src/backup_baseline/`:

- **Classificação**: database, execution_history, memory, knowledge,
  cognitive_evaluation, learning_data, evolution_data, observability_data,
  configuration, models, generated_artifacts, deployment_metadata —
  cada uma critical, recoverable ou temporary, com dono.
- **Política por classe**: frequência, retenção, RPO, RTO, tipo de storage,
  criptografia/controle de acesso/lifecycle declarados. Frequência maior
  que o RPO declarado bloqueia.
- **Evidência**: registro de backup com manifesto sha256 declarado,
  verificação e frescor; restore test com resultado e consistência.
  Nada é copiado/restaurado por este módulo.
- **Ordem de recuperação**: passos com dependências e checkpoints.
- **Gate**: `baseline_ready` só sem blockers; vazio = "insufficient data".

API `/api/v1/backup-baseline/*` (read nos GET, execute nos POST) e CLI
`scripts/backup_baseline_report.py` (exit 0 só se ready, 2 caso contrário).
