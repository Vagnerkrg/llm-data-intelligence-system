# Runbook — Production Health (#127)

## Componente unavailable/degraded
1. Identificar o check que falhou (`reasons` no dashboard) e o runbook do
   componente; classificar severidade com impacto declarado (`/classify`).
2. Diagnosticar dependência vs. processo: liveness falhando = processo não
   se recupera sozinho (restart pelo procedimento existente); readiness
   falhando com liveness ok = dependência/configuração.
3. Mitigar (rollback/restart/degraded mode) pelos procedimentos existentes
   (#126/#138) — esta camada não executa recuperação.
4. Verificar: registrar observações frescas + verificação `recovery` com
   evidência e `verified_by`; prontidão só volta com todos healthy.

## "insufficient data"
Faltam observações frescas declaradas — não é saúde. Declarar a partir das
sondas reais (health endpoints/pipeline) antes de concluir qualquer coisa.

## Threshold critical sem runbook
Declarar `runbook_link` no threshold; alerta crítico sem procedimento é
ruído, não ação.
