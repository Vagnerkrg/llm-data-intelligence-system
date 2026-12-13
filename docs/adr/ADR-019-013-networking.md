# ADR-019-013 — Networking local/provider-neutral (V1.32 #156)

## Contexto
A issue #156 pede arquitetura de networking cloud (segmentação,
load balancing, TLS, egress controlado, observabilidade). Não há
orçamento para nuvem paga nem provedor escolhido.

## Decisão
Modelar a camada em `src/networking` com stdlib apenas:
segmentos edge/app/private-data/egress, validação de segmentação
(dados nunca públicos), política deny-by-default com auditoria sem
segredos, seleção de backend health-aware recommendation-only,
lifecycle de certificados TLS a partir de expirações declaradas,
alertas sobre métricas declaradas e capacidade declarada.
Custo mensal 0.0; nada provisiona recursos, altera DNS/firewall ou
move tráfego real. Valores ausentes viram "insufficient data".

## Consequências
Quando houver provedor/orçamento, o modelo vira a especificação
para IaC (plan/review/apply) sem contaminar o domínio. Compatível
com #150 (capacidade), #151 (performance), #152/#161 (recovery)
e #157 (persistência privada).
