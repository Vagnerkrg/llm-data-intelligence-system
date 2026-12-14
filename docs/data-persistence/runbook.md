# Data & Persistence Architecture — Runbook (#134)

## Modelo
Perfis declarados via `LLM_PERSIST_PROFILES` (JSON), um por tipo:
`transactional`, `execution_history`, `cognitive_memory`,
`cognitive_knowledge`, `cognitive_evaluation`,
`cognitive_learning`, `cognitive_evolution`, `observability`,
`artifacts`, `ephemeral_cache`.

Cada perfil declara: consistência, durabilidade, criticidade,
backup, sensibilidade, retenção/arquivamento, particionamento
(estratégia + chave) e política de escrita (timeout/retry
idempotente).

## Regras
- Dado crítico persistente exige backup declarado.
- Cache nunca é fonte primária de verdade.
- Histórico/observabilidade/artefatos são append-only/imutáveis.
- Dado confidential/restricted exige encryption at rest declarada.
- Deleção é planejada, nunca executada aqui; legal hold bloqueia;
  deleção crítica/sensível exige aprovação humana.
- Schema: aditivo é compatível; remoção/retype exige major +
  plano de transição (execução de migração é da #157).

## Operação
- CLI: `python scripts/persistence_report.py` (exit 0 só se ok,
  2 em insufficient data/violations).
- API: `/api/v1/persistence/*` (GET read, POST execute).
- Auditoria local em `data/persistence/audit.jsonl`.
- Nenhuma conexão com banco/storage é aberta por este módulo.
