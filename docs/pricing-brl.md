# Precos em reais e licencas (issue #213)

Decisao registrada conforme Plano de Produto aprovado:

- Precos em reais (BRL), assinatura mensal, ancorados no
  mercado brasileiro; valores finais so apos teste com dados
  reais e aprovacao explicita do Vagner.
- `src/billing/pricing.py` e um modelo de proposta: bandas de
  ancora e custos entram como configuracao explicita, o uso
  observado vem do ledger auditavel (#198) e das cotas (#197),
  e nenhuma proposta vira preco vendavel sem aprovacao do dono,
  dentro da banda e cobrindo o custo.
- Licencas on-premise por maquina entram como assentos
  (`machine_seats`) na mesma proposta/preco (#209/#212).
- Beta roda com Groq gratis e hospedagem gratis, entao o custo
  unitario pode ser zero hoje; o modelo mantem o custo explicito
  para reprecificar quando houver provider/VPS pagos.

Fora do escopo: preco final publicado, checkout, gateway e
qualquer cobranca real (gate da issue #212 continua valendo).
