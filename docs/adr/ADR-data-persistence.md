# ADR — Data & Persistence Architecture by Data Type (#134)

## Contexto
O sistema produz dados muito diferentes (transacional, histórico de
execução, memória/conhecimento cognitivo, observabilidade,
artefatos, cache). Tratar todos igual gera risco: cache como fonte
de verdade, dado crítico sem backup, retenção indefinida.

## Decisão
Arquitetura declarada por tipo de dado em `src/persistence`:
taxonomia com durabilidade/consistência/criticidade esperadas,
retenção com ciclo hot → archive → delete planejado (legal hold
bloqueia, deleção crítica exige aprovação, nada é executado),
particionamento conceitual (estratégia/chave; hot partition só de
amostras declaradas) e evolução de schema (aditivo compatível;
remoção/retype exige major + plano de transição).

## Fronteira com #157
#157 (`src/database`) cobre catálogo de serviços, planejamento de
migrações/DDL, governança e saúde. #134 cobre o desenho de
persistência por tipo de dado. Nenhum dos dois conecta em banco,
provisiona serviço gerenciado ou move dado.

## Consequências
Provider-neutral, stdlib apenas, custo local 0.0. Sem declaração,
o resultado é "insufficient data" — nunca arquitetura presumida.
