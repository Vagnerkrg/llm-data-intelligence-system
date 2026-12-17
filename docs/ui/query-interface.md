# Query Interface — issue #105

Interface principal de consulta do LLM Data Intelligence System,
sobre a arquitetura #101, o Application Shell #102, o API Client
#103 e Authentication & Authorization #104. Vanilla, sem build nem
dependências: funciona offline on-premise e como frontend estático
SaaS.

## Fluxo

```
User → Query Input → Validation (UX) → Submit → API Client (#103)
     → POST /ask → execution_id → UI state → Execution View
```

A UI só coleta a pergunta. Não implementa reasoning/planning, não
executa tools e não acessa Memory/Knowledge diretamente. A API é a
fonte da verdade; validação no frontend é UX e nunca substitui a
validação do backend.

## Componentes

- `frontend/query.js` — camada de estado da consulta
  (`initial/empty/ready/loading/processing/success/error/timeout/
  cancelled`), validação, limite de tamanho, mapeamento sanitizado
  de erros, pipeline textual, exemplos e histórico recente só em
  memória.
- `frontend/query.d.ts` — tipos da camada.
- `frontend/query.css` — estilos consumindo os tokens da #101.
- `frontend/app.js` — Query Page no shell: formulário acessível
  (label, `aria-describedby`, contador com `aria-live`, erro com
  `role="alert"`), Enter envia / Shift+Enter quebra linha, botão
  Analisar com disabled state, botão Cancelar durante o envio,
  feedback com estágios textuais (não só cor), exemplos clicáveis e
  consultas recentes.
- Rota `#/execution/<execution_id>`: o `execution_id` retornado é
  persistido no estado da UI e a navegação vai para a Execution
  View (preparada; o dashboard completo é issue própria).

## Validação e limite

- Pergunta vazia ou só espaços: erro de validação, nada é enviado.
- Limite de tamanho da UI: `queryMaxLength` (padrão 4000,
  configurável 100–20000). É um guardrail de UX; o limite real do
  backend, quando publicado, continua autoritativo — 400/422 da
  API são tratados como erro de validação.
- Caracteres de controle (exceto tab/quebra de linha) são
  rejeitados no frontend; o backend revalida tudo.

## Erros (mensagens fixas e sanitizadas)

Detalhe interno, stack e corpo da resposta nunca são exibidos. Só
`correlation_id`/`execution_id` (identificadores seguros) podem
aparecer para suporte.

| Situação | Comportamento |
|---|---|
| 400 / 422 | erro de validação, revisar o texto |
| 401 | sessão não autenticada/expirada (auth #104 limpa e vai ao login) |
| 403 | sem permissão para enviar consultas (sessão mantida) |
| 500 | erro interno genérico |
| 502 / 503 | serviço temporariamente indisponível |
| timeout (408/504/cliente) | estado `timeout`, tentar novamente |
| cancelamento | estado `cancelled`; aborta a requisição em andamento, sem afirmar que a execução no backend foi cancelada |
| rede / contrato | mensagens genéricas próprias |

Submit duplicado é bloqueado enquanto `loading/processing`. Sem o
escopo `execute` declarado pelo backend, o botão fica desabilitado
(reflexo de autorização; o backend recheca). Sem API client, o
estado é erro de indisponibilidade — nenhuma rota é inventada.

## Histórico recente e exemplos

- Recentes: só em memória nesta aba (nunca web storage), até
  `queryRecentLimit` (padrão 5), com botão para limpar. Recarregar
  a página apaga — custo aceito para não persistir perguntas do
  usuário no navegador.
- Exemplos: textos genéricos estáticos, sem dado de negócio
  inventado.

## Acessibilidade e responsivo

Label ligado ao textarea, ajuda e contador via `aria-describedby`,
feedback em região `aria-live`, erros com `role="alert"`, estágios
com marca + palavra de estado, alvos ≥44px herdados do shell,
breakpoints 480/768 do `query.css` sobre os do shell
(480/768/1024/1280).

## Gate declarado

`src/ui_query/` registra evidência da entrega (tópicos da issue,
validações #102/#103/#104/V1.29/V1.30, aprovação independente,
frescor). Vazio = "insufficient data". Ready não prova que uma UI
implantada funciona contra o backend real.
