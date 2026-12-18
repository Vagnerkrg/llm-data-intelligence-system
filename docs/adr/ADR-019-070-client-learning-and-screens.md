# ADR-019-070 — Aprendizado isolado por cliente e telas servidas

Status: aceito (gaps #346, itens 2 e 3; Refs #346, #257, #267, #268)

## Contexto

A fila combinada terminou (UI #101–#118 mergeadas). Nos gaps, sem o
servidor Moto G7, os próximos itens executáveis eram aprendizado
isolado por cliente e telas ligadas às rotas reais. A pipeline de
planilhas (#268) e os insights por tema (#267) existiam como módulos
sem ligação com upload/ask nem persistência; `frontend/` e as artes
de branding não eram servidos por rota nenhuma.

## Decisão

- `src/client_learning/`: base própria por (conta, contexto
  pessoal/corporativo), um arquivo JSON atômico por base, nomeado por
  SHA-256 da identidade (a conta não vira nome de arquivo). Sem
  consentimento explícito nada é aprendido; a planilha ainda é
  processada e o relatório de qualidade devolvido. Aprende perfil de
  planilha (fonte, colunas, tipos, valores frequentes limitados),
  sinônimos/mapa de categorias, significados de códigos ensinados e
  perguntas frequentes/temas. Linhas brutas não são guardadas.
  Diretório por `LLM_CLIENT_LEARNING_DIR` (padrão
  `data/client-learning`).
- API `/api/v1/client-learning/{conta}/{contexto}/...`: leituras com
  chave read-only, mutações com escopo execute, e `X-Account-Id`
  obrigatoriamente igual à conta da rota (divergência = 403).
- Telas: `GET /app` e `/app/<arquivo>` servem somente `frontend/`
  (caminho resolvido conferido, sem listagem); artes oficiais em
  `/assets/branding/<grupo>/<arquivo>`, decodificadas com SHA-256
  conferido — o caminho que o manifest PWA já referenciava. A tela
  passa a se chamar Pergunta aí, com favicon/apple-touch oficiais.

## Limites honestos (seguem na #346)

- A chave de API ainda é global: `X-Account-Id` evita cruzamento
  acidental, não é autenticação por conta/sessão. Isolamento aqui é
  de armazenamento e de rota; autorização por conta é gap restante.
- Upload ainda é JSON de linhas (CSV tratado); XLSX/abas/joins e a
  ligação automática ao `/ask` seguem pendentes.
- Servir a tela não prova uso em navegador real contra backend
  implantado, nem .exe/QR reais (#259/#260).
- Insights de produto continuam só ideias/temas com consentimento
  (#267); esta base é do cliente e só ele a consulta. Nenhum dado de
  cliente é misturado, vendido ou vazado.
