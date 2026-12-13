# ADR: App technology — PWA first, stores later (issue #200)

## Status
Accepted (Plano de Produto aprovado em 2026-12-05; preparacao em 2026-12-06).

## Context
O produto precisa de app de celular com login, upload de arquivos e
resultados, na mesma conta pessoal + corporativo, sem orcamento para
nuvem paga nesta etapa.

## Decision
- **PWA primeiro**: um unico codigo web instalavel (manifest + service
  worker nas proximas issues da Fase 3), sem taxa de loja e sem revisao
  de loja para cada release.
- **Lojas depois**: empacotar o mesmo PWA (ex.: TWA/Capacitor) quando
  houver receita e demanda comprovada.
- **Hospedagem gratis agora** (servidor de laboratorio + free tiers),
  VPS quando houver receita.
- **Precos em reais**, ancorados no mercado brasileiro; valores finais
  so apos teste com dados reais.
- Manifesto gerado de uma unica config validada
  (`src/pwa/manifest.py`), stdlib/provider-neutral, sem servicos pagos.

## Consequences
- Instalacao e atualizacao imediatas pelo navegador; recursos nativos
  avancados ficam para a fase de lojas.
- A shell do PWA (login, upload, perguntas) entra nas issues #201+.
