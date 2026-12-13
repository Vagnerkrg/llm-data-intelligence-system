# Hospedagem publica estavel do beta (issue #239)

Objetivo: beta acessivel publicamente, de forma estavel e sem custo,
para os inscritos da lista do site testarem -- URL publica HTTPS
respondendo `/health` e a PWA, redeploy reproduzivel a partir da
`main`, nenhum segredo exposto.

## Decisao / gates

- Alvos sem custo apenas: servidor Moto G7 do Vagner (`moto_g7`) ou
  free tier provider-neutral (`free_tier`). VPS/plano pago fica fora:
  gate de receita + aprovacao explicita do Vagner (issue #215).
- **Nenhuma conta nova e nenhum gasto sem aprovacao explicita do
  Vagner.** Um alvo `free_tier` sem essa aprovacao fica bloqueado
  (`account_not_approved_by_owner`); o Moto G7 nao exige conta nova.
- Variaveis so por secret, nomes documentados e valores nunca:
  `LLM_API_KEY`, `GROQ_API_KEY`. `DEBUG=false` em production.

## Modelo verificavel

`src/hosting/beta.py` (stdlib, provider-neutral) registra o alvo e os
bloqueios antes de o beta poder ser chamado de pronto:

- URL publica obrigatoriamente HTTPS, sem credenciais embutidas e sem
  query/fragment;
- deploy somente da `main`;
- bloqueios explicitos: sem URL ainda, conta nao aprovada, secret
  faltando (por nome), debug ligado, `/health` ou PWA nao verificados;
- `public_status()` e seguro para publicar (nomes, nunca valores);
- `redeploy_plan()` lista os passos ordenados de redeploy e rollback
  para o commit anterior registrado.

## Redeploy (documentado)

1. Buscar a `main` e registrar o commit que sera publicado.
2. Subir o app desse commit no alvo do beta.
3. Configurar os secrets por nome no host (valores nunca no repo).
4. Confirmar `DEBUG=false`.
5. Verificar `GET <url>/health` e a PWA em `<url>/`.
6. Em falha, voltar ao commit anterior registrado.

## Estado honesto

Este PR entrega o modelo, os testes e este runbook. A URL publica em
si so existe depois que o Vagner aprovar o alvo (Moto G7 exposto ou
conta free tier) -- nenhuma conta foi criada e nenhum custo foi
assumido aqui. Com o alvo aprovado e publicado, registram-se a URL e
as verificacoes de `/health`/PWA para fechar os criterios de aceite.
