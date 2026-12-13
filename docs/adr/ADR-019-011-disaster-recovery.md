# ADR-019-011 — DR local verificável, restore nunca destrutivo sem aprovação

Status: accepted (V1.32 #152)

## Contexto

A #152 pede Disaster Recovery, Backup e Business Continuity com
RPO/RTO, validação periódica e game days. Sem nuvem paga e sem
provedor escolhido, a implementação é local e provider-neutral.

## Decisão

- Camada `src/dr/` em stdlib: backup local com manifesto e
  SHA-256 por arquivo, verificação de integridade, plano de
  restore, restore simulado em diretório novo, drills (game
  days) cronometrados, métricas e dashboard a partir de eventos
  registrados em JSONL. Custo local 0.0, nenhuma API de nuvem.
- Segredos nunca entram no backup: arquivos com padrão de
  segredo (.env, credentials, *.pem, *.key etc.) são excluídos
  e registrados como excluídos no manifesto.
- Restore sobre dados existentes é destrutivo e recusado sem
  aprovação explícita. Restore de backup corrompido é recusado
  pela verificação de integridade antes de copiar qualquer byte.
- RPO/RTO: metas são declaradas pelo operador
  (LLM_DR_RPO_TARGET_HOURS / LLM_DR_RTO_TARGET_HOURS); sem meta
  ou sem medição, o resultado é "insufficient data" — nunca um
  número inventado. RTO só conta de drill medido.
- API `/api/v1/dr/*` (leitura nos GET, execute nos POST), CLI
  `scripts/dr_report.py` com exit code para CI, runbook em
  `docs/disaster-recovery/runbook.md`.

## Consequências

Hoje, sem backups/drills registrados, o dashboard honesto é
"insufficient data". Failover regional real entra depois, quando
houver provedor, alimentando os mesmos eventos e métricas.
