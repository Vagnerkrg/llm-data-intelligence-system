# Telas do app ligadas as rotas reais (gaps #346)

`GET /app/pergunta.html` serve a tela do app (pt-BR, responsiva):
entrar, cadastrar, recuperar senha, verificar e-mail, enviar
planilha CSV/XLSX e perguntar com fontes. A sessao vive somente no
cookie HttpOnly do servidor; nenhum token ou senha e guardado no
navegador, em URL ou em log.

Rotas do fluxo (somente sessao valida; a conta vem da sessao):

- `POST /api/v1/app/datasets?context=personal|corporate&learn=0|1`
  com o arquivo binario no corpo e `X-Filename`. Limites: 30 MB,
  20.000 linhas, 50 colunas (ver docs/demo-cadastro). XLSX le a aba principal com a biblioteca
  padrao. `learn=1` e o opt-in explicito para o perfil entrar no
  aprendizado isolado da conta/contexto.
- `GET /api/v1/app/datasets` lista os conjuntos da propria conta.
- `DELETE /api/v1/app/datasets/{id}` exclui um conjunto proprio.
- `POST /api/v1/app/ask` responde de forma deterministica sobre a
  planilha enviada (total, media, maximo, minimo, contagem e total
  por grupo), sempre com fontes. Sem planilha, 404 orientando o
  envio. Nenhum dado entra no indice global.

Persistencia: JSON atomico 0600 por (conta, contexto) sob
`LLM_APP_DATASETS_DIR` (padrao `data/app-datasets`), instancia
unica por enquanto.

Limites honestos: abas adicionais do XLSX e juncoes entre planilhas
ainda nao entram; a pergunta do app e deterministica sobre o arquivo
enviado (o `/api/v1/ask` com RAG segue para a base de conhecimento);
provedor de e-mail real para recuperacao/verificacao segue gap com
aprovacao do dono. Nada aqui expoe dado de cliente na internet.

## Conectar celular e PWA instalavel (gaps #346 / #260)

- `GET /app/companion.html`: tela movel do acompanhante (parear e
  perguntar com fontes). A sessao do aparelho e gerada no proprio
  celular, fica somente na memoria da pagina e viaja no header
  `X-Companion-Token`; nada em armazenamento do navegador.
- `frontend/manifest.webmanifest` + `frontend/service-worker.js`:
  PWA instalavel (icones oficiais 192/512/maskable). O service
  worker cacheia somente a casca publica; `/api/` vai direto para
  a rede e resposta autenticada/dado de cliente nunca entra no cache.
- Rotas de pareamento (conta sempre da sessao; isolamento total):
  `POST /api/v1/companion/invites` gera convite de uso unico com
  expiracao curta (QR contem so token temporario + id opaco; nunca
  senha/chave/IP/porta/caminho), `POST /api/v1/companion/claim`
  registra o aparelho pendente enviando so o hash da sessao dele,
  `GET /pending`, `POST /invites/{id}/approve|reject`,
  `GET /devices`, `DELETE /devices/{id}` (revogacao) e
  `GET /status` + `POST /ask` do acompanhante com fontes.
  Claim invalido/expirado/usado: mesmo erro generico. Persistencia
  JSON atomico 0600 sob `LLM_COMPANION_DIR`, somente hashes.
- Limite honesto: a tela mostra o conteudo do convite e o codigo
  manual para colar/digitar no celular; a renderizacao da imagem
  do QR e a leitura por camera entram na prova com o iPhone do
  dono. Transporte fora da rede local (relay/TLS) segue etapa
  posterior aprovada; nada aqui expoe o PC na internet.
