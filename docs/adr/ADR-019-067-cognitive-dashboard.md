# ADR-019-067 — Cognitive Dashboard

Status: proposto (staging da issue #116, aguardando integração).

## Contexto

As views #105–#110 e #114 mostram cada dimensão da execução
separadamente. A issue #116 pede a visão consolidada — estado
cognitivo, execução, avaliação, learning e evolution numa única
interface — sem duplicar lógica de backend, sem inferir estados e
sem transformar o dashboard em nova fonte de verdade.

## Decisão

- Camada vanilla `frontend/cognitive-dashboard.js`, sem build/
  dependências, compatível com SaaS e on-premise offline, na rota
  `#/cognitive/<execution_id>` do shell.
- Consolidação somente dos modelos públicos do API Client (#103):
  execution, cognitive state, trace, memory, knowledge, learning,
  evolution e system status. Summaries são contagens/campos
  declarados; transições são copiadas de eventos do trace que
  declaram estágio+status, na ordem retornada.
- Falha de seção secundária = estado partial nomeando as seções;
  401/403 em qualquer chamada limpa todos os dados; escopo `read`
  (#104) é pré-condição e nenhuma chamada ocorre sem ele.
- Atualização automática é polling sequencial limitado, só com
  status não terminal declarado, parando em terminal/saída da
  rota/orçamento esgotado — mesmo padrão de #106/#107/#114.
- Renderização segura: `textContent` apenas, sem storage/
  `innerHTML`/`fetch` na view, resposta sanitizada e truncada,
  status com marca + palavra (nunca só cor).
- Gate declarado `src/ui_cognitive_dashboard/` no padrão das
  issues #101–#115 (aprovação independente, vazio =
  "insufficient data"); o gate não recebe payloads do dashboard.

## Consequências

- O usuário entende resposta, processo, avaliação e evolução sem
  abrir cinco views; detalhe continua nas views próprias.
- Seções que o backend não declarar aparecem como indisponíveis/
  sem dados — honestidade preferível a número fabricado. Se o
  contrato publicar summaries dedicados, a fiação é aditiva.

CI retrigger note: duplicate renderer renamed; re-running checks.
