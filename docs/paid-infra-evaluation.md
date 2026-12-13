# Avaliação de infraestrutura paga (issue #215)

Modelo preparatório em `src/billing/infra.py` (stdlib,
provider-neutral). Nenhum serviço pago é contratado, provisionado
ou tornado obrigatório por esta etapa.

## Decisões registradas

- Hospedagem grátis agora (servidor de laboratório Moto G7 +
  free tiers); VPS só quando houver receita.
- Infraestrutura paga só após o produto pronto e só com aprovação
  explícita do Vagner.
- Números (métrica observada, limiar, custo mensal, receita) entram
  como configuração a partir de medição real — nunca inventados.
  Sem evidência confirmada, a decisão é permanecer grátis
  (`insufficient_data`).

## Gates da avaliação

1. Gargalo confirmado: amostras > 0 e observado >= limiar.
2. Opção precisa cobrir todos os gargalos confirmados; vence a
   mais barata.
3. Etapa paga exige, nesta ordem: produto pronto, receita > 0,
   custo <= receita e aprovação explícita. Sem aprovação, é só
   proposta (`propose_paid`).

Fora do escopo: contratar VPS/serviço gerenciado, escolher
provedor, migrar produção ou qualquer gasto real.
