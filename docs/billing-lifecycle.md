# Faturamento, cancelamento, inadimplencia e downgrade (issue #214)

Modelo preparatorio stdlib/provider-neutral (`src/billing/lifecycle.py`):

- Fatura mensal em BRL com valor vindo de configuracao (proposta
  aprovada na #213); nenhum preco inventado, nenhum gateway,
  checkout ou cobranca real nesta etapa.
- Pagamento idempotente; fatura anulada nao pode ser paga.
- Inadimplencia: janela de tolerancia configuravel mantem acesso;
  apos ela, direito de uso suspenso sem apagar dados da conta.
- Cancelamento vale no fim do periodo pago (acesso nunca cortado
  antes), com reativacao antes do vencimento.
- Downgrade aplica na renovacao e preserva dados/historico/uso.

Fora do escopo: conta em gateway (Mercado Pago PF/Asaas seguem
hipoteses nao aprovadas da #212), emissao fiscal, reembolso real
e qualquer cobranca de verdade -- tudo exige aprovacao explicita
do Vagner (+ contador) antes.
