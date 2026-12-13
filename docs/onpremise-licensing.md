# Licenciamento por maquina (issue #209)

Assinatura mensal com licencas por maquina no on-premise, mesma conta
pessoal + corporativo (Plano de Produto aprovado). Precos em reais so
apos teste com dados reais; nenhum preco e inventado aqui.

- Ativacao: cada maquina ocupa 1 assento (seat), identificada so pelo
  hash SHA-256 do identificador -- dado bruto de hardware nunca e
  guardado.
- Contagem: assentos usados/disponiveis sempre derivados das
  ativacoes; reativar a mesma maquina e idempotente; desativar libera
  o assento.
- Expiracao: licenca expirada ou revogada bloqueia novas ativacoes;
  renovacao precisa estender o vencimento e reativa licenca expirada.
- Sem servico pago obrigatorio nesta etapa (provider-neutral, stdlib).

Fora do escopo: cobranca/gateway, emissao de chave assinada,
verificacao online/offline no instalador e precos.
