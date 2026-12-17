# ADR-019-068 — End-to-end cognitive user flow (#117)

## Contexto
As views #105–#116 existem como peças; falta o fluxo único
Query → execução → exploração → resultado, com contexto preservado
e recuperação coerente.

## Decisão
Camada vanilla `frontend/e2e-flow.js` apenas de contexto/
navegação/recuperação sobre o shell da #116: sem fetch, sem web
storage, sem lógica cognitiva duplicada, sem segredos (ids opacos +
resumo de query truncado em memória). API Client (#103) segue dono
da comunicação e auth (#104) da sessão; 401 retoma após login,
403 não. Retry limitado, polling só em running com orçamento.
Gate declarado `src/ui_e2e_flow/` com evidência e aprovação
independente; vazio = "insufficient data".

## Consequências
Fluxo demonstrável ponta a ponta com testes sob Node; validação
contra backend/navegador reais fica para a integração, sem
inventar contrato nem estado.

Note: CI retrigger after Deploy development instability (all other checks green).
Note: second CI retrigger after Deploy production instability (10/11 green).
