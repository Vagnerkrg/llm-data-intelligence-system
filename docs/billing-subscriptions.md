# Pagamento e assinatura — modelo preparatório (issue #212)

Fase 5 do Plano de Produto. Esta etapa é **só o modelo**, sem
gateway real:

- Nenhuma conta de gateway foi criada e nenhuma será criada sem
  aprovação explícita do Vagner.
- Hipóteses registradas no plano de recebimento: validação sem PJ
  via Mercado Pago PF; com CNPJ, Asaas. São hipóteses, não
  aprovações. O enquadramento deve ser validado com contador.
- Preços em reais (BRL), mensais, ancorados no mercado brasileiro;
  valores finais só após teste com dados reais — nenhum preço é
  inventado no código, ele entra como configuração explícita.
- Conta única pessoal + corporativo; no on-premise, a assinatura
  carrega os assentos de máquina (`machine_seats`, issue #209).
- Direito de uso (`entitled`) só após evento de pagamento
  confirmado; eventos de webhook são idempotentes (replay não
  ativa nem estende de novo).
- Segredos só por nome (`BILLING_WEBHOOK_SECRET`), nunca por valor.

Fora do escopo: criar conta em gateway, checkout real, emissão
fiscal, preços finais e qualquer cobrança de verdade.
