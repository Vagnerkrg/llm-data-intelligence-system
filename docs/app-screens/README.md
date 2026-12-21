# Telas do app ligadas as rotas reais (gaps #346)

`GET /app/pergunta.html` serve a tela do app (pt-BR, responsiva):
entrar, cadastrar, recuperar senha, verificar e-mail, enviar
planilha CSV/XLSX e perguntar com fontes. A sessao vive somente no
cookie HttpOnly do servidor; nenhum token ou senha e guardado no
navegador, em URL ou em log.

Rotas do fluxo (somente sessao valida; a conta vem da sessao):

- `POST /api/v1/app/datasets?context=personal|corporate&learn=0|1`
  com o arquivo binario no corpo e `X-Filename`. Limites: 5 MB,
  5.000 linhas, 50 colunas. XLSX le a aba principal com a biblioteca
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
