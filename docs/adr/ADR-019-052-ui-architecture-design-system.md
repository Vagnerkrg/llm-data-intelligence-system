# ADR-019-052 — UI blueprint framework-agnostic, tokens como fonte única

Status: proposta (issue #101, aguardando integração/revisão).

## Contexto

A V1.31 precisa de uma UI demonstrável sobre os contratos V1.29 e a
segurança V1.30, servindo ao SaaS futuro e à instalação on-premise,
sem orçamento para serviços pagos e sem travar a escolha de
framework das próximas issues.

## Decisão

1. Blueprint desacoplado: páginas, componentes, estados e contratos
   definidos sem framework; implementação pode adotar um framework
   depois sem redefinir arquitetura, navegação ou padrões visuais.
2. Design tokens como fonte única (`src/ui_architecture/tokens.py`
   espelhado em CSS/JSON), com contraste WCAG AA verificado por
   teste e sincronia entre espelhos também testada.
3. Credencial nunca no cliente persistido: sessão `httpOnly`
   (on-premise/BFF e SaaS OIDC+PKCE); API key, enquanto existir, só
   em memória da aba.
4. Retry automático só em leitura idempotente; criação de execução
   nunca é repetida sozinha.
5. Gate declarado de completude do blueprint (tópicos da issue,
   validações V1.29/V1.30/acessibilidade/responsivo, aprovação
   independente), no padrão das issues anteriores: vazio =
   "insufficient data", ready não prova implementação futura.

## Consequências

- Shell estático de referência demonstra padrões sem backend.
- Próximas issues implementam páginas contra este blueprint.
- Trocar framework não muda tokens, estados nem contratos.
