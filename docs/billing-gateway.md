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

## Adaptador sandbox testável (fake gateway)

`src/billing/sandbox.py` prova o fluxo ponta a ponta sem rede, sem
conta e sem dinheiro: sessão de checkout hospedada → pagamento
confirmado/recusado → webhook assinado (HMAC) e idempotente entregue
ao entitlement do `BillingEngine` (#255) → cancelamento mantém acesso
até o fim do ciclo pago e depois revoga; inadimplência bloqueia após
a tolerância sem apagar dados e pagamento tardio reativa.

- Provider-neutral e determinístico (IDs sequenciais de sandbox);
  o adaptador recusa qualquer modo que não seja `sandbox`, logo nunca
  cobra de verdade nem substitui o gateway real.
- Preço só da configuração já aprovada (planos do engine + acesso
  extra); quem chama não informa valor e nenhum preço novo é criado
  ou publicado aqui.
- Cartão nunca entra (campos de cartão são recusados); segredo de
  webhook é de teste, vem de fora e não é logado.
- Testes: `tests/test_billing/test_sandbox.py` (pagamento ponta a
  ponta, webhook repetido/forjado, cancelamento, inadimplência,
  sessão expirada, fail-closed).

Isso fecha a parte testável da #240. Continua faltando, atrás do
gate: escolher o gateway, criar a conta, validar com contador,
sandbox real do provedor e só então produção.

## Fora de escopo

Criar conta no gateway, emitir nota fiscal, preço final e cobrança
real — tudo depende do gate acima.
