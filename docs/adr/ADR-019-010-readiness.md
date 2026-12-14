# ADR-019-010 — Readiness baseado em evidência, nunca em suposição

Status: accepted (V1.32 #163)

## Contexto

A #163 pede validação de prontidão para produção/nuvem. Sem
orçamento para nuvem paga e sem provedor escolhido, declarar
"pronto" sem evidência seria inventar resultado.

## Decisão

- Camada `src/readiness/` em stdlib, provider-neutral, sem chamar
  API de nuvem. Checklist padrão de 21 checks em 8 categorias
  (configuração, segurança, dados, observabilidade, performance,
  resiliência, deploy, operações), com severidades
  blocker/major/minor.
- Cada check só conta com evidência fresca registrada (CI,
  operador, drill). Sem evidência = "unknown"; evidência velha =
  "stale"; cobertura abaixo do mínimo = veredito
  "insufficient data". Nunca "ready" por suposição.
- Gate: produção exige todos os blockers passando; staging pode
  passar com majors abertos, nunca com blocker aberto. Waivers
  exigem motivo, dono, validade e aprovação; waiver vencido ou
  sem aprovação não conta.
- API `/api/v1/readiness/*` (leitura nos GET, execute nos POST),
  CLI `scripts/readiness_report.py` com exit code para CI,
  auditoria JSONL de evidências e waivers. Custo local 0.0.

## Consequências

Hoje, sem evidências registradas, o veredito honesto é
"insufficient data" — exatamente o comportamento desejado. A
validação em nuvem real entra depois alimentando evidências
(drills, scans, load test) sem mudar o motor.
