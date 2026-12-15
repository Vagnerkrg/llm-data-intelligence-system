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
- Alvo mínimo registrado: **0,80**, status `pending_owner_approval`.
  É proposta para decisão do Vagner, não aprovação: enquanto não for
  aprovado, o gate bloqueia `meets_target`/cobrança mesmo com nota
  máxima. Rebaixar exige motivo registrado + aprovação.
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
- Próximos passos: Vagner aprova/ajusta o alvo 0,80; coletar respostas
  dos 11 casos no servidor; rodar, registrar o relatório e repetir a
  cada mudança relevante (regressão detectável).

## Fora de escopo / gates

- Nenhum alvo final inventado: o valor mínimo é decisão do Vagner.
- Nenhum custo, conta ou segredo envolvido; o runner não chama provider
  nem lê segredos.
