# UI Observability & System Status Dashboard (V1.31, #114)

> Estado honesto: implementação em staging, aguardando integração
> após #101–#111. Nenhum contrato foi inventado para esconder lacunas.

## Contrato consumido
A issue descreve o fluxo `GET /system/status`, mas o contrato público
publicado na #103 expõe `apiClient.getSystemStatus()` sobre o
`GET /health` já existente, retornando `status`, `app`, `version` e
`environment`. O dashboard consome somente esse método do API Client:
não chama rota inventada, não faz health check direto, não acessa
infraestrutura/banco e não reproduz lógica de observabilidade.

Componentes (API, Agent Runtime, Cognitive Pipeline, Memory,
Knowledge, Learning, Evolution, Database, External Dependencies),
métricas (latência, uptime, execuções ativas/totais, falhas recentes,
disponibilidade), incidentes e resumo de observabilidade são
renderizados **somente quando declarados pelo backend** no modelo —
quando o contrato for expandido, a view já sabe exibi-los sem inferir
saúde de componente algum.

## Estados e mapeamento
`operational/healthy/ok/up` → Operacional; `degraded/partial` →
Degradado; `unavailable/down/failed/error` → Indisponível;
`maintenance` → Em manutenção; qualquer outro valor → Desconhecido
(nunca tratado como saudável). Indisponível nunca é exibido como
vazio. Estados da view: `idle/loading/ready/partial/unavailable/
error`; partial mantém a última verificação bem-sucedida, rotulada.
Indicadores usam marca + palavra, nunca só cor.

## Refresh
Refresh manual por botão e automático configurável
(`systemStatusAutoRefresh`, `systemStatusRefreshIntervalMs` com
mínimo de 10s, `systemStatusRefreshMaxAttempts` com teto), sequencial
e interrompido ao sair da rota — sem carga excessiva. "Última
verificação" usa o timestamp declarado pelo backend quando presente;
senão, o horário da verificação feita nesta interface.

## Permissões e proteção de dados
O status geral, versão e ambiente (allowlist) são públicos. Detalhes
de componentes, métricas, incidentes e observabilidade só são
renderizados com o escopo `read` declarado pelo backend
(permission-aware); sem ele, a UI informa a limitação sem exibir os
dados. 401/403 limpam qualquer detalhe da tela (401 ≠ 403, #104).
Metadata é sanitizada: chaves com aparência de segredo/host/endpoint
são omitidas e valores com aparência de segredo, e-mail, IP ou host
interno são mascarados. Renderização só via `textContent`.

## Acessibilidade e responsivo
`role="status"`/`aria-live` no status geral, `aria-busy` no loading,
`role="alert"` em erro, botão de refresh alcançável por teclado com
alvo ≥44px, layout responsivo (480px) e `prefers-reduced-motion`,
sobre os tokens da #101. Funciona offline on-premise e em SaaS, sem
build nem dependências.

## Gate declarado
`src/ui_system_status/` cataloga os tópicos da issue; pronto só com
declaração fresca, aprovada por segunda pessoa, validada contra o
contrato real do backend, issues #103/#104/#106/#107/#109/#111 e
compatibilidade V1.28/V1.29/V1.30. Vazio = "insufficient data". O
gate não prova comportamento em navegador nem saúde de componente.
