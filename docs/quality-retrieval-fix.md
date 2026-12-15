# Qualidade 0,0909 — causa e correção (issue #242)

Rodada 2026-12-15-r1 no Moto G7 (`/api/v1/ask` autenticado): mean 0,0909,
alvo aprovado 0,80. Investigação (logs do servidor + código + probe de
retrieval sem LLM) mostrou que **não era o índice**: os 49 documentos
indexados (Superstore/Olist/UCI + resumo) contêm os fatos de 8 dos 11
casos e a recuperação top-3 traz o documento certo na maioria.

## Causas

1. **Roteamento sem fallback (principal).** `AnalysisRouter` manda
   qualquer pergunta com "quantos/total/média/maior/percentual..." para
   `analysis` antes de considerar `hybrid`. `DataAnalysisAgent` só
   reconhece 4 padrões fixos; no resto devolve `operation="unknown"`.
   Na rota `analysis` o RAG nunca era chamado, `DecisionEngine`
   devolvia `unknown` e o usuário recebia "Não foi possível processar
   a pergunta." — mesmo com a resposta no índice.
2. **Crash sem fallback.** O padrão "categoria + maior" lê
   `data/raw/olist/...`, caminho que não existe no servidor (datasets
   públicos ficam em `data/public-test/`): `FileNotFoundError` virava
   HTTP 500/resposta vazia (2 casos), inclusive na rota `hybrid`,
   descartando a resposta do RAG já obtida.
3. **Fontes genéricas.** `_public_sources` expunha só
   `source/type/score`, e `source` no índice é categoria
   (`products`/`customers`/`summary`). `dataset/file/title` já estavam
   nos metadados e eram descartados.
4. **Normalização do avaliador.** A resposta correta do caso de
   desconto veio com espaço fino de milhar ("1 393", "135 376,06");
   remover o espaço quebra os padrões `1[.,]393` e pontuou 0.
5. **CloudWalk ausente do índice.** Nenhum documento CloudWalk está
   carregado no servidor (só Superstore/Olist/UCI): os 3 casos
   CloudWalk são impossíveis hoje (o de "risco" pontuou 1,0 só pela
   palavra "risco" na recusa). Carregar o dataset do case ou retirar
   os casos é decisão do dono — não foi inventado dado nem removido
   caso nesta correção.

## Correção

- `HybridQueryEngine`: análise `unknown`/inválida ou com exceção cai
  para o RAG (rota `analysis` e `hybrid`); análise válida segue igual.
- `IntelligenceSystem._public_sources`: inclui `dataset/file/title`.
- `answer_evaluation.normalize_answer`: espaço (fino/nbsp/comum) entre
  dígitos vira "." antes de casar os fatos.

## Pendente após merge (aprovação do Vagner)

Atualizar o Moto G7 para a main, decidir o CloudWalk (carregar ou
retirar casos) e rerodar a rodada completa; só então declarar novo
score. Embeddings por hash têm scores baixos (<0,40 em todas as
perguntas do probe), o que torna o filtro de domínio do
`RAGQueryEngine` inócuo — melhoria futura, fora desta correção.
