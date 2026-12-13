# Gateway de cobrança real (issue #240) — Pergunta aí

Núcleo preparatório provider-neutral em `src/billing/gateway.py`.
Nenhum gateway é chamado, nenhuma conta é criada e nenhum cartão é
armazenado nesta etapa.

## Gate obrigatório

Antes de criar qualquer conta ou cobrar: aprovação explícita do
Vagner + validação com contador (enquadramento fiscal/MEI) + preço
aprovado (#213) + sandbox verificado antes de produção. Sem o gate
completo, o checkout é recusado (fail-closed).

## Hipóteses registradas

- Mercado Pago PF — validação inicial.
- Asaas com CNPJ — operação com empresa.

## Contrato de segurança

- Checkout hospedado pelo gateway; cartão nunca passa pelo produto.
- Webhook assinado (HMAC-SHA256, comparação em tempo constante) e
  idempotente: repetido não duplica direito de uso; forjado é recusado.
- Direito de uso só após pagamento confirmado; falha/cancelamento
  revoga conforme o ciclo de vida (#214) e o paywall (#255).
- Segredos apenas por nome (`GATEWAY_API_KEY`,
  `GATEWAY_WEBHOOK_SECRET`), valores só no cofre/secret.

## Fora de escopo

Criar conta no gateway, emitir nota fiscal, preço final e cobrança
real — tudo depende do gate acima.
