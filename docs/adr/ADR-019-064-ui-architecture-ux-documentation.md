# ADR-019-064 — UI Architecture & UX Documentation (#113)

## Contexto
A V1.31 (issues #101–#112) definiu arquitetura, shell, API client,
auth, views e testes de integração da UI, cada um com sua documentação.
Faltava a consolidação oficial de arquitetura/UX e um gate honesto de
cobertura documental.

## Decisão
- Documento consolidado em `docs/ui/overview.md` + runbook em
  `docs/ui/runbook.md`, indexando os documentos de #101–#112.
- Gate declarado em `src/ui_docs/`: catálogo dos tópicos da issue,
  declaração fresca com aprovação independente, validação contra
  implementação e #112, compatibilidade V1.29/V1.30. Vazio =
  "insufficient data". O gate não lê o repositório nem prova
  comportamento em navegador real.
- Estado honesto registrado: módulos da UI aguardando integração;
  lacunas conhecidas (sem endpoint de listagem de execuções, sem
  endpoints de sessão/login/OIDC no backend, campo de conteúdo de
  Knowledge não publicado) documentadas sem inventar contrato.

## Consequências
Novos desenvolvimentos seguem o overview + documentos por módulo;
divergência entre doc e código se resolve a favor do código, com a
documentação corrigida na mesma entrega.
