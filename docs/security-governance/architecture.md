# Security & Governance — Arquitetura consolidada (V1.30, issue #100)

Documento oficial que consolida arquitetura, políticas, mecanismos e
responsabilidades de Security & Governance. Ele indexa a documentação de
cada módulo (#91–#99) em vez de duplicá-la; em caso de divergência, o
documento do módulo e o código prevalecem, e esta página deve ser
corrigida.

> **Estado honesto:** a autenticação por API key com escopos read/execute,
> rate limiting, security headers, input security (#94, middleware) e
> audit logging básicos já existem no runtime. Os módulos #91–#99 foram
> integrados e mergeados com suas APIs e documentos, mas boa parte é
> baseline declarado com gate fail-closed: produtores de eventos,
> autorização por rota e consumo de receipt de governança ainda não
> estão religados em todos os caminhos runtime. Este documento descreve
> o desenho aprovado e o estado declarado, não uma garantia de
> enforcement em todos os caminhos. O gate `src/security_docs/` registra
> cobertura documental declarada e aprovada — ele não prova enforcement.

## Princípios

Security by design; least privilege; defense in depth; fail secure;
deny by default; explicit permissions; no implicit privileges; data
minimization; secure logging; auditable operations; traceable security
events; controlled tool execution; controlled cognitive actions;
controlled evolution actions; externalized secrets; security independent
from business logic.

## Arquitetura e boundaries

```text
User
↓ Authentication
↓ Authorization
↓ API Security
↓ Input Validation
↓ Application Layer
↓ Governance
↓ Agent Runtime
↓ Cognitive Pipeline
↓ Observability
↓ Audit Trail
```

Cross-cutting: Authentication, Authorization, Input Security, Secrets,
Data Protection, Audit, Tool Governance, Cognitive Governance, Evolution
Governance, Secure Observability. Cada boundary tem enforcement point,
decisão padrão `deny` e modo de falha `fail_secure`
(`docs/security-architecture/architecture.md`, #91).

Governança de uma ação:

```text
Action → Authentication Context → Authorization → Governance Policy
→ Risk Assessment → Decision (ALLOW | DENY | REQUIRE APPROVAL)
→ Execution → Audit → Observability
```

## Quem pode acessar e como a identidade é validada

Somente identidades autenticadas. Hoje: API key (`X-API-Key`) com escopo
read ou execute; sem chave configurada, rotas protegidas falham fechadas
(503); chave ausente/inválida retorna 401 genérico. O baseline #92
(`docs/authentication/architecture.md`) formaliza `Identity`,
`AuthenticationContext` e verifier injetado (mecanismo substituível:
token/sessão/OAuth2/mTLS e futura UI), credencial apenas por referência —
valor de credencial nunca entra em eventos, logs ou relatórios — e
propagação de identidade via `contextvars`.

## O que cada identidade pode executar (autorização e access control)

Deny-by-default e least privilege (#93,
`docs/authorization/architecture.md`): deny explícito vence allow e role;
role wildcard-equivalente é rejeitada; `owner_only` protege recurso por
dono; contexto não autenticado/expirado é negado; 403 genérico sem vazar
política; toda decisão gera evento. Catálogo read/execute/admin das
famílias execution, trace, memory, knowledge, learning e evolution.
Access policies são versionadas e aprovadas por segunda pessoa.

## Entradas externas (input security)

Validação fail-closed antes do Agent Runtime e das tools (#94,
`docs/input-security/architecture.md`): limite de body (413), JSON
malformado/chave duplicada/número não-finito (400), profundidade e
amplificação limitadas, limites de string/lista/chaves, schema com tipos
(bool nunca é número), Unicode NFC com rejeição de controle/bidi/
surrogate, limites de query/path/headers e anti-CRLF. Erro sanitizado
(path + code, nunca o valor). Entrada válida não é alterada
semanticamente.

## Onde ficam os secrets (secrets e configuration security)

Fora do código e do repositório: variáveis de ambiente/secret store,
referenciadas por nome (#95 `docs/config-security/architecture.md`,
#121 referências/rotação, #144 paridade entre ambientes). Configuração
tipada em public/private/secret; `SecretValue` nunca renderiza o valor;
segredo sem default, placeholder ou curto é rejeitado com fail-fast
citando só nomes de campos; scanner de vazamento retorna regra + linha,
nunca o valor. Em staging/production (strict): `DEBUG=false`, chave real
obrigatória, segredo só vindo de secret store; CI usa chave efêmera
gerada na hora, nunca segredo real.

## Dados sensíveis, classificação, redaction/masking e retenção

Classificação public/internal/confidential/secret por campo (#96,
`docs/data-protection/architecture.md`): redaction sempre para
secrets/credentials/tokens/API keys/auth; masking de dados pessoais e de
negócio; prompt/response omitidos ou hash por padrão. Retenção declarada
por classificação (secret = 0 dias) com descarte; retenção de auditoria
declarada no baseline #97. Data minimization: coletar e reter só o
necessário à operação auditável.

## O que pode ir para logs (secure logging)

Logs JSON sanitizados, traces com conteúdo controlado e erros
sanitizados (#96): nunca segredo, credencial ou dado sensível em claro;
campo sensível aparece pelo nome, valor mascarado. Observabilidade segue
o mesmo contrato (#135/#159): proibição de segredo/PII e de labels de
alta cardinalidade.

## Auditoria e eventos

Audit trail tipado (#97, `docs/audit-trail/architecture.md`): 21 tipos
de evento (auth, autorização, acesso, execução, tools, cognição,
evolução, configuração, privilegiado/admin, policy decision, falhas),
com actor/resource/action/outcome/severity e contexto (execution_id,
correlation_id). Sanitização descarta campo com aparência de segredo por
nome e redige valor suspeito. Persistência JSONL append-only com
hash-chain SHA-256: alteração, remoção ou reordenação é detectável
(detecção, não prevenção contra quem tem o arquivo). Registrar nunca
quebra a operação auditada; falhas de auditoria são contadas, nunca
silenciosas. Governance events e security events seguem o mesmo formato
e são rastreáveis por execution_id/correlation_id — é assim que um
incidente é investigado (ver runbook).

## Governança de tools, cognição e evolução

`GovernanceService` deny-by-default (#98,
`docs/governance/architecture.md`): tool desconhecida, ausência de
política ou principal não autenticado = deny; nenhum privilégio implícito
para Agent Runtime, Learning ou Autonomous Evolution. Tool policies:
classificação de risco, parâmetros permitidos/proibidos (só nomes, nunca
valores), limites por execução e por janela. Cognitive policies cobrem
learning/knowledge/memory; evolution policies controlam ações de
evolução autônoma. Risk levels low–critical: alto risco exige aprovação;
operação proibida nunca é overridável; override só de
`require_approval`, por segunda pessoa e com motivo. ALLOW emite receipt
single-use com expiração que a execução consome — receipt forjado,
reutilizado ou expirado é recusado (anti-bypass). Falha de governança =
deny (fail safely).

## Security failure handling

Falha de autenticação → 401 genérico + evento; autorização → 403
genérico + evento; input inválido → 400/413 sanitizado; governança
indisponível → deny; auditoria indisponível → operação segue, falha
contada e visível no summary; configuração insegura em ambiente strict →
fail-fast na subida. Nenhuma falha expõe detalhe interno, política ou
valor sensível.

## Threat model (resumo)

Ativos: identidades/credenciais, dados do usuário, memória/conhecimento,
tools e ações cognitivas/evolutivas, trilha de auditoria. Ameaças
consideradas: credencial ausente/roubada/compartilhada, escalação de
privilégio, input malicioso (oversized, nested, Unicode, injeção),
vazamento de segredo em código/log/trace, tool/cognição/evolução fora de
política, adulteração da auditoria, configuração insegura por ambiente.
Mitigações são os boundaries acima; riscos residuais honestos: chave
única compartilhada no runtime atual, `/ask` legado sem proteção por
decisão documentada, `pip-audit` advisory, e enforcement completo dos módulos
#92–#98 ainda dependente de religação runtime. Este resumo não substitui revisão de
segurança dedicada.

## Responsabilidades por camada

- **API:** autenticação, escopos, rate limit, headers, validação de
  entrada, erro sanitizado, OpenAPI fiel aos contratos.
- **Application Layer:** autorização por recurso/ação, contexto de
  identidade propagado, nenhuma regra de negócio contornando governança.
- **Governance:** políticas versionadas/aprovadas, decisão
  allow/deny/require_approval, receipts, registro de decisões.
- **Agent Runtime / Cognitive Pipeline:** avaliar governança antes de
  agir, consumir receipt, nunca receber valor de credencial.
- **Memory / Knowledge / Cognitive Learning / Autonomous Evolution:**
  acesso só via políticas cognitivas/de evolução, sem privilégio
  implícito, ações auditadas.
- **Observability:** telemetria sanitizada, correlação, alertas sem
  segredo/PII.
- **Audit Trail:** registro append-only íntegro, leitura restrita
  (admin + owner), retenção declarada.
- **Deployment:** segredos externalizados por ambiente, strict
  fail-closed, imagem pinada, nenhuma credencial em imagem/print/log.

## Integrações

API consome os boundaries na ordem do diagrama; Agent Runtime recebe
contexto autenticado/autorizado e decisão de governança; Observability e
Audit Trail recebem eventos sanitizados correlacionados; Memory,
Knowledge, Cognitive Learning e Autonomous Evolution são recursos
governados, não atalhos. A futura UI consumirá recursos protegidos com o
mesmo contrato (autenticação substituível #92, escopos, erro sanitizado),
sem segredo no cliente. Preparação para deployment/cloud/enterprise:
provider-neutral, sem serviço pago obrigatório, políticas e referências
de segredo por ambiente (#121/#130/#144).

## Security testing

Suíte cross-boundary #99 (`docs/security-test-suite/architecture.md`):
cenários de 401/403 genéricos, input malicioso, redaction em
log/trace/erro/resposta, scan de segredo hardcoded, governança
allow/deny/require_approval e anti-bypass, auditoria correlacionada e
tamper detection, pipeline completo com correlation id. Resultados só
valem declarados após execução real, com aprovador independente.

## Índice dos módulos

| Área | Documento |
|---|---|
| Arquitetura (#91) | `docs/security-architecture/architecture.md` |
| Autenticação (#92) | `docs/authentication/architecture.md` |
| Autorização (#93) | `docs/authorization/architecture.md` |
| Input security (#94) | `docs/input-security/architecture.md` |
| Secrets/config (#95) | `docs/config-security/architecture.md` |
| Data protection/logging (#96) | `docs/data-protection/architecture.md` |
| Audit trail (#97) | `docs/audit-trail/architecture.md` |
| Governança (#98) | `docs/governance/architecture.md` |
| Testes de segurança (#99) | `docs/security-test-suite/architecture.md` |
| Runbook | `docs/security-governance/runbook.md` |

Compatibilidade V1.27/V1.28/V1.29 e validação contra implementação e
testes #99 são declaradas no gate `src/security_docs/` após a integração;
nada aqui afirma compatibilidade não executada.
