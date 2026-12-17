# UI Release Readiness & Hardening (#118)

Etapa final da V1.31: consolidar qualidade, estabilidade,
performance, acessibilidade, segurança e documentação da UI antes
de integração com deployment/cloud. Vale para SaaS e on-premise
(mesma UI estática, sem build obrigatório, funciona offline).

## Quality gates (ordem)

Code Quality → Type Safety → Tests → Accessibility → Security →
Performance → Production Build → End-to-End Validation →
Release Ready. Um gate reprovado bloqueia os seguintes; findings
críticos/altos abertos bloqueiam release (gate declarado em
`src/ui_release/`, API `/api/v1/ui-release/*`, CLI
`scripts/ui_release_report.py`, exit 0 só quando ready).

Scanner estático de hardening: `ui_release_report.py --scan
frontend/` procura `innerHTML`, web storage, `eval`,
`document.write`, URLs `http://` externas, valor com aparência de
segredo em config JSON e `fetch` fora do API Client/shell. O
relatório traz só regra/arquivo/linha — nunca o valor encontrado.
Scanner limpo não prova segurança; é guardrail de revisão.

## UI release checklist

- [ ] Reviews: código, arquitetura, boundaries, estado, API
      Client, auth, autorização, erros/loading/empty/unavailable,
      responsivo, acessibilidade, dados sensíveis, config de
      frontend/ambiente, segredos, segurança.
- [ ] Lint, formatter, type checking (quando aplicável) passando.
- [ ] Testes unitários, componente, integração (#112), e2e (#117),
      acessibilidade e regressão passando.
- [ ] Build de produção e bundle validados (ou artefato estático
      validado, enquanto não houver bundler).
- [ ] Config runtime/API/auth validadas; autorização 401≠403.
- [ ] Performance: loading, transições, requisições, polling,
      telemetria (#115), observabilidade/System Status (#114).
- [ ] Views validadas: Query, Execution, Trace, Memory,
      Knowledge, Learning, Evolution, History, Cognitive
      Dashboard, navegação, refresh, rota direta, back/forward.
- [ ] Viewports mobile/tablet/desktop, teclado, leitor de tela.
- [ ] Recuperação de erro, retry limitado, timeout, interrupção
      de autenticação, negação de autorização, proteção de dados
      sensíveis. Nenhum segredo/credencial exposto.
- [ ] Dependency audit e performance audit (quando aplicável).
- [ ] Findings críticos/altos corrigidos; restantes classificados.
- [ ] README, docs de UI/arquitetura, roadmap e release notes
      atualizados com números verificados.
- [ ] Gate declarado com aprovador independente e evidências.

## Demo checklist

- [ ] Backend de demonstração no ar e `/health` respondendo.
- [ ] Config pública sem segredos; modo de auth da demo definido.
- [ ] Roteiro: Query → Cognitive Dashboard → Trace → Memory/
      Knowledge → Learning/Evolution → History → System Status.
- [ ] Estados de erro/indisponível demonstráveis sem dados reais.
- [ ] Nenhum dado pessoal, segredo ou detalhe de acesso na tela.

## Troubleshooting

- **401**: sessão ausente/expirada — login novamente; a rota de
  retorno é preservada. **403**: autenticado sem escopo — não é
  problema de login; verificar escopos no backend.
- **History unavailable**: backend ainda não publica listagem de
  execuções; estado honesto, não é falha da UI.
- **Erro de contrato**: resposta fora do contrato público; conferir
  versão do backend (V1.29/V1.30) antes de culpar a view.
- **Timeout ≠ erro do servidor**: retry manual limitado; `ask()`
  nunca repete automaticamente para não duplicar execução.
- **Partial**: seção secundária falhou; dados principais seguem
  visíveis e rotulados.

## Rollback

UI é estática e versionada com o repositório: rollback = voltar ao
artefato/commit anterior da UI e republicar os arquivos estáticos,
sem migração de dados (nenhum estado do usuário fica no navegador).
Config pública volta junto; segredos nunca estiveram no bundle,
então não há rotação causada pelo rollback da UI. Validar
`/health`, login e Query após o rollback.

## Known limitations / technical debt (honesto)

- Backend sem endpoint de listagem de execuções (History
  unavailable), sem sessão/login/OIDC publicados (provedor
  injetado na implantação), sem cancelamento de execução.
- Knowledge sem campo de conteúdo dedicado no contrato público.
- Sem bundler: artefato estático vanilla; "production bundle" é a
  árvore `frontend/` validada pelo scanner e pelos testes.
- Validação em navegador real/leitor de tela ainda pendente na
  integração; testes atuais rodam as camadas sob Node.
