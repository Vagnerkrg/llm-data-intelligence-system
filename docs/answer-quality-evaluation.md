# Qualidade das respostas — primeiro teste com dados reais (issue #216)

## Decisão

Avaliação repetível com dataset público conhecido e respostas conferíveis:
caso CloudWalk (3.199 transações CNP, 391 chargebacks, taxa de 12,22% —
números verificados no case do portfólio).

## Como funciona

- `src/quality/answer_evaluation.py` (stdlib, provider-neutral): casos com
  fatos esperados, pontuação por fato encontrado, fontes obrigatórias
  (resposta sem fonte vale metade), veredito `insufficient_data` sem
  amostras — nenhum número de qualidade inventado.
- Alvo (`target`) é configuração explícita, registrado antes de declarar
  qualidade; a métrica é determinística e repetível.
- Execução no servidor de laboratório (Moto G7) com o provider do beta
  (Groq grátis aprovada): gate exige dataset carregado + secrets presentes
  **por nome** (`GROQ_API_KEY`, `LLM_API_KEY`), nunca valores.

## Estado

- Harness + casos prontos e testados.
- Rodada real no servidor depende de carregar o dataset (hoje `/ask`
  autenticado responde sem dataset, sem inventar) — registrada como
  próximo passo da #216/#217, sem declarar qualidade antes da medição.

## Fora de escopo

- Declarar qualidade sem rodada medida; serviços pagos; expor acesso ou
  segredos do servidor.
