# Qualidade das respostas — métrica, alvo e rodadas (issue #242)

Base: harness da #216 (`src/quality/answer_evaluation.py`) com dataset
público conferível (CloudWalk) e fontes obrigatórias.

## O que esta etapa entrega

- `src/quality/quality_gate.py`: rodadas repetíveis versionadas
  (`run_round`), alvo mínimo como configuração explícita aprovada pelo
  dono (`QualityTarget`), detecção de regressão entre rodadas do mesmo
  dataset, mudança de alvo com motivo registrado (rebaixar exige motivo
  + aprovação) e gate para cobrar (`charging_gate`).
- Sem amostras medidas, o veredito é `insufficient_data` — qualidade
  nunca é declarada sem medição.
- Alvo não aprovado pelo dono não libera o gate, mesmo com nota alta.

## Conjunto versionado v1 e alvo registrado (2026-12-14)

- `data/quality/answer_quality_v1.json` (`answer-quality-v1`): 11 casos
  de perguntas/respostas esperadas sobre datasets públicos conferíveis —
  CloudWalk (3), Sample Superstore (3), Olist (3) e UCI Online Retail
  (2) — com procedência, licença e hashes registrados no próprio
  arquivo. Os agregados esperados foram calculados e conferidos em
  2026-12-13; nenhum dado de cliente. Atenção à licença: Olist é
  CC BY-NC-SA 4.0 (uso interno não comercial; aqui entram só os
  agregados esperados, não o dataset).
- Métrica repetível registrada no arquivo: `mean_case_score` — média
  das notas por caso (fatos encontrados / fatos esperados; sem fontes
  vale metade; sem amostras, `insufficient_data`).
- Alvo mínimo registrado: **0,80**, status `approved` (aprovado pelo Vagner em 2026-12-14).
  Rebaixar exige motivo registrado + aprovação.
- `src/quality/dataset.py`: carrega e valida o conjunto (ids únicos,
  fonte declarada, regex válida, alvo no intervalo).
- `scripts/quality_round.py`: rodada repetível a partir de um arquivo
  de respostas coletadas do produto
  (`{"case_id": {"answer": "...", "sources": ["..."]}}`), com relatório
  JSON por rodada, comparação de regressão com a rodada anterior
  (`--previous`) e código de saída para CI (0 atinge alvo aprovado sem
  regressão; 1 abaixo/insuficiente/regressão; 2 erro de entrada).

Exemplo:

```bash
python scripts/quality_round.py --answers answers.json \
  --round-id 2026-12-14-r1 --previous report-anterior.json \
  --out report-2026-12-14-r1.json
```

## Estado honesto

- Ainda **não há rodada formal medida** contra este conjunto: as 5
  perguntas reais de 2026-12-13 foram qualitativas e não substituem a
  rodada. Qualidade só será declarada com relatório de rodada real
  (respostas coletadas da rota autenticada no servidor, datasets
  carregados) atingindo o alvo aprovado.
- Próximos passos: coletar respostas
  dos 11 casos no servidor; rodar, registrar o relatório e repetir a
  cada mudança relevante (regressão detectável).

## Fora de escopo / gates

- Nenhum alvo final inventado: o valor mínimo é decisão do Vagner.
- Nenhum custo, conta ou segredo envolvido; o runner não chama provider
  nem lê segredos.

## Conjunto oficial v2 — holdout promovido (2026-12-19)

- Decisão do Vagner em 2026-12-19: o holdout vira oficial. O conjunto
  oficial passa a ser `data/quality/answer_quality_v2.json`
  (`answer-quality-v2`), padrão de `src/quality/dataset.py` e de
  `scripts/quality_round.py`: **22 casos** = 11 do v1 (ajuste) + 11 do
  holdout congelado antes da rodada de 2026-12-19. Nenhum caso
  removido, alvo mantido em **0,80** aprovado.
- Rodadas medidas no Moto G7 em 2026-12-19 (rota autenticada, com
  fontes): v1 **0,8485** (11/11) e holdout **0,9091** (11/11, 10 casos
  em 1,0). Score combinado oficial v2 dessas rodadas: **0,8788**
  (22 casos), acima do alvo.
- Caso fraco mantido no conjunto, sem maquiagem:
  `holdout-olist-credit-card` zerou (documento de pagamento no índice
  fora do contexto; o modelo disse que não encontrou em vez de
  inventar número) — próximo alvo de retrieval, em rodada nova
  declarada.
- Ressalva de desenho: os fatos do holdout estavam nos resumos já
  indexados (recortes e perguntas novos), então ele mede
  generalização sobre o índice atual, não sobre dado nunca indexado.
  Um próximo holdout deve usar casos ainda não vistos — depois da
  promoção, estes 22 são o conjunto de regressão oficial, não mais
  holdout.
- O arquivo v1 permanece no repo como histórico; rodadas antigas
  continuam comparáveis entre si. Regressão oficial daqui em diante é
  v2 contra v2.
