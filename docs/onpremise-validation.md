# Validacao do pacote na bancada e em PC limpo (issue #211)

Antes de oferecer o pacote on-premise a um cliente, ele e validado
em dois ambientes obrigatorios (Plano de Produto aprovado;
auditoria de alinhamento de 2026-12-13):

- **Bancada oficial**: servidor de laboratorio Moto G7 (so servidor),
  com boot automatico validado em 2026-12-12. Checks: instalacao,
  subida automatica no boot, health, banco local persistente, cache
  de sessao apagado ao fechar, ativacao de licenca e atualizacao
  com backup.
- **PC limpo**: validar como um usuario validaria, incluindo
  ensinar o Vagner a clonar/rodar o produto na maquina dele como
  usuario. Checks: clonar e rodar como usuario, instalacao, health,
  banco local persistente, cache de sessao apagado ao fechar,
  ativacao de licenca e atualizacao com backup.

Regras do gate (`src/onpremise/validation.py`):

- Check so conta como aprovado com evidencia registrada do que foi
  executado e observado; numero so verificado por execucao.
- Evidencia nunca carrega detalhe de acesso nem valor de segredo
  (endereco, porta, usuario, caminho, chave) -- o modelo recusa.
- O gate so libera com os dois ambientes aprovados na mesma versao
  do pacote; check faltante ou falhado bloqueia.
- Sem servico pago obrigatorio nesta etapa (provider-neutral).

Fora do escopo: instalador .exe final, canal de distribuicao,
precos e a execucao fisica da validacao no PC do Vagner (etapa
acompanhada com ele).
