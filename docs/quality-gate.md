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

## Fora de escopo / gates

- Nenhum alvo final inventado: o valor mínimo é decisão do Vagner.
- Rodada real no servidor depende do dataset carregado (#241).
- Nenhum custo, conta ou segredo envolvido.

<!-- ci retrigger 2026-12-13: deploy production falhou sem anotacao; revalidar -->
