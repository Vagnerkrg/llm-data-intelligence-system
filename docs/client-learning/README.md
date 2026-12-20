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

## Autenticação por conta (gaps #346)

Defina `LLM_ACCOUNT_API_KEYS` como JSON `{"conta": "chave"}` no
ambiente do servidor (nunca no código/chat). Com isso, rotas de
aprendizado isolado e `/api/v1/ask` com `X-Account-Id` exigem a
chave da própria conta; chave global/readonly/de outra conta recebe
403. Sem a variável, vale o modo legado de chave única
(single-tenant/dev). Valor malformado falha fechado (503).

## Cadastro/login com sessão (gaps #346)

Usuário cadastrado na conta pode acessar a própria base e o
`/api/v1/ask` com a sessão (cookie HttpOnly), sem chave de API;
sessão de outra conta recebe 403. Detalhes, cadastro fechado por
padrão e limites: `docs/user-auth/README.md`.
