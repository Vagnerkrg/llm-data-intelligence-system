# Qualidade 0,6515 — recuperação ciente de dataset (issue #242)

Rodada 2026-12-15-r2 no Moto G7: mean 0,6515, alvo aprovado 0,80.
Inspeção do índice do servidor (49 documentos) mostrou que os fatos que
faltaram **existem** no índice — documento de visão geral do Superstore
com vendas/lucro/margem totais, documento da subcategoria Bookcases com
prejuízo e documento de visão geral da Olist com o frete de 14,21% de
preço+frete. Eles só não entraram no contexto:

1. **Dataset citado ignorado.** Perguntas nomeando um dataset recuperavam
   documentos de outro (casos CloudWalk voltaram com fontes Olist).
2. **top_k=3 pequeno demais** para pergunta agregada que precisa do
   documento de visão geral + documentos de detalhe (todas as
   subcategorias deficitárias; frete geral + categoria maior).
3. **Contexto sem dataset/arquivo/título** — o modelo não distinguia
   total do dataset de subtotal de segmento (superstore-totals respondeu
   um subtotal como se fosse o total).
4. **CloudWalk ausente do índice.** Nenhum documento CloudWalk carregado;
   os números verificados vivem no repo do case
   (`cloudwalk-risk-analyst-case`, README: 3.199 transações CNP, 391
   chargebacks, 12,22%). Sem carregar, esses casos são impossíveis.

## Correção

- `VectorIndex.search(metadata_contains=(campo, trecho))`: filtro por
  metadado; vetor de norma zero pontua 0 em vez de NaN.
- `RAGQueryEngine.detect_dataset_filter`: detecta o dataset citado na
  pergunta a partir dos valores `dataset` presentes no índice (genérico:
  dataset novo entra sem mudar código) e restringe a recuperação a ele.
- `top_k` padrão 3 → 5; contexto passa a incluir dataset/arquivo/título.
- Prompt: número exato do contexto, total ≠ subtotal, enumerar todos os
  itens que atendem à condição, responder as duas partes da pergunta.
- `src/quality/public_dataset_summary.py`: gera documentos de resumo
  determinísticos a partir do CSV público (totais vendas/lucro/margem,
  subcategorias deficitárias, frete geral + maior categoria, contagem e
  taxa de chargeback quando há coluna `has_cbk`). Carregar o CloudWalk
  vira passo reproduzível a partir do arquivo, sem número digitado à mão.

## Pendente após merge (aprovação do Vagner)

Atualizar o Moto G7, carregar o CSV do CloudWalk gerando os resumos,
reindexar e rerodar a rodada completa; só então declarar novo score.
Nenhum caso foi removido e o alvo 0,80 não foi alterado.
