# Aprendizado isolado por cliente (gaps #346)

Base própria por conta e contexto (pessoal × corporativo), com
consentimento explícito. Quanto mais o cliente usa — planilhas,
códigos ensinados, perguntas — mais o produto se molda a ele, sem
misturar nem vazar dado entre clientes.

## Rotas (X-API-Key + X-Account-Id igual à conta da rota)

- `POST /api/v1/client-learning/{conta}/{contexto}/consent`
  `{enabled, erase}` — ligar/desligar e apagar a base.
- `POST .../spreadsheets` `{source, rows, category_map}` — trata a
  planilha (pipeline #268) e, com consentimento, aprende o perfil.
- `POST .../teach` `{kind: synonym|code|column, key, value}`.
- `POST .../questions` `{question}` — pergunta frequente + tema.
- `GET .../profile` e `GET .../resolve?term=...` (read-only ok).

## Ligação ao /ask

`POST /api/v1/ask` com `X-Account-Id` + `X-Client-Context`
(`personal|corporate`): a pergunta é enriquecida só com sinônimos,
códigos e significados de coluna daquela conta/contexto (glossário
anexado, texto original preservado) e registrada como frequente —
tudo apenas com consentimento. A resposta traz
`metadata.values.client_learning` (`consent`, `applied`,
`recorded`). Sem os cabeçalhos, comportamento anterior; um
cabeçalho sem o outro ou contexto inválido = 422 (falha fechado).

Telas em `GET /app/`; artes oficiais em `/assets/branding/...`.
Detalhes e limites: `docs/adr/ADR-019-070-client-learning-and-screens.md`.
