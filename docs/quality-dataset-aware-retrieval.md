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

## Rodada 2026-12-19 (Moto G7 atualizado): 0,8485 — alvo atingido

O servidor ainda rodava código anterior a esta correção (top_k=3, sem
filtro por dataset) e o índice tinha 49 documentos sem CloudWalk; a
rodada da madrugada repetiu 0,6515. Na mesma manhã, com aprovação do
Vagner ("ataca a qualidade no servidor agora"):

- Código do servidor atualizado para a main atual (+ esta correção),
  com backup do `src/` e do índice anteriores no aparelho.
- CloudWalk carregado do CSV do case (`transactional-sample.csv`,
  3.199 transações, 391 chargebacks, 12,22% — calculados do arquivo
  por `summarize_csv`, nenhum número digitado) e resumos do
  Superstore mesclados (inclui a listagem de subcategorias
  deficitárias Tables/Bookcases/Supplies). Índice: 49 → 62 documentos.
- Simulação local do retrieval mostrou o resíduo: mesmo com filtro,
  o documento de visão geral ficava fora do top-5 em
  `superstore-totals` e `olist-freight` (documentos de segmento
  ranqueavam acima). Correção: pergunta agregada ("totais", "margem",
  "representa"...) ou de prejuízo fixa primeiro o resumo
  correspondente ("visão geral"/"deficitárias") **do dataset citado**
  (`_pin_summary_documents`); pergunta de detalhe mantém o ranking
  por similaridade.
- Reindexação virou passo reproduzível:
  `scripts/reindex_public_test.py` + `src/quality/public_index.py`
  mesclam resumos de CSVs públicos no `documents.jsonl` (documento
  existente vence em título duplicado) e reconstróem o índice.
- Rodada completa na rota autenticada do servidor:
  **mean 0,8485, verdict `meets_target`, sem regressão**
  (relatório `report-2026-12-19-dia.json`). Casos fracos restantes:
  `cloudwalk-total` 0,5 (respondeu 391 chargebacks, não citou as
  3.199 transações), `superstore-discount` 0,5 e `olist-late` 0,3333
  por formato de número sem separador de milhar ("1393", "96478")
  que os patterns do conjunto não casam — fato presente, formato
  divergente; registrado sem afrouxar o conjunto nem o alvo.

Nenhum caso foi removido e o alvo 0,80 não foi alterado. Qualidade
≥0,80 era um dos gates do beta fechado; os demais (teste do Vagner,
autenticação por conta) seguem na issue #346.
