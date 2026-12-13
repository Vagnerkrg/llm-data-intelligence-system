# Hospedagem do SaaS para o lancamento (issue #207)

Decisao vigente (Plano de Produto + auditoria 2026-12-13): hospedagem
gratis agora — servidor de laboratorio + free tiers — e VPS somente
quando houver receita e com aprovacao explicita do Vagner. Nenhum
servico pago e obrigatorio nesta etapa; nenhum preco e assumido aqui.

## Beta
- Provedor de IA do beta: Groq no plano gratuito (aprovado em 2026-12-12).
- Chaves somente como secrets (`LLM_API_KEY`, `GROQ_API_KEY`): nunca no
  codigo, no chat ou em documento. Este repositorio registra apenas os
  nomes e se estao configurados.
- Gate de production ja fechou verde com os secrets configurados e
  `DEBUG=false`; o modelo em `src/pwa/hosting.py` mantem esse estado
  verificavel (nomes apenas, sem valores).

## Etapas
1. `lab_server` — servidor de laboratorio (gratis, etapa atual).
2. `free_tier` — free tiers provider-neutral (gratis).
3. `vps` — gated: so com receita iniciada + aprovacao explicita.

O gate impede marcar a VPS como permitida sem receita e aprovacao, e
impede marcar o lancamento como pronto sem os secrets configurados,
debug desligado e o provedor do beta conforme a decisao.
