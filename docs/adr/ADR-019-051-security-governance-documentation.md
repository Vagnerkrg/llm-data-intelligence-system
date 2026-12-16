# ADR-019-051 — Documentação consolidada de Security & Governance (#100)

## Contexto

A V1.30 definiu boundaries e módulos de segurança/governança (#91–#99),
cada um com sua documentação. Faltava o documento oficial consolidado que
responde quem acessa, como identidade/operações/dados/tools/cognição são
protegidos e como incidentes são investigados, sem depender da
implementação interna.

## Decisão

- `docs/security-governance/architecture.md` consolida e indexa os
  documentos dos módulos, sem duplicá-los; divergência resolve a favor
  do módulo/código e exige correção da página consolidada.
- `docs/security-governance/runbook.md` cobre investigação, rotação,
  vazamento, governança e auditoria.
- Gate declarado `src/security_docs/`: cobertura só existe com
  declaração fresca, aprovada por segunda pessoa, mapeando cada tópico
  exigido a uma referência de documento e declarando validação contra
  implementação, testes #99 e compatibilidade V1.27/V1.28/V1.29. Sem
  declaração = "insufficient data". O gate não lê o repositório e não
  prova enforcement em runtime.
- Estado de integração é declarado com honestidade no documento
  (runtime atual vs módulos aguardando integração).

## Consequências

- Custo local 0.0, stdlib apenas, provider-neutral.
- README linka o documento consolidado e o runbook nesta integração.
  OpenAPI/roadmap/maturity dashboard/engineering checkpoint seguem
  tópicos do gate: só contam atualizados quando declarados após a
  atualização real.
- CI instável no build da imagem (falha rápida de setup) exige nova
  execução completa antes do merge; nunca mergear vermelho.
- Nova tentativa de CI após falhas rápidas repetidas no build.
