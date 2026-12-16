# Security Runbook (issue #100)

Procedimentos operacionais. Nunca cole segredo, credencial, IP, usuário
ou porta em ticket, print ou log compartilhado; referencie segredos só
pelo nome.

## Investigar um evento de segurança

1. Pegue `execution_id`/`correlation_id` do alerta ou da resposta da API.
2. Consulte o audit trail por execution_id, actor, resource, action,
   tipo e período (`/api/v1/audit-trail/*`, leitura restrita).
3. Verifique a integridade da cadeia (`verify_chain`) antes de confiar
   nos registros; divergência = tratar como adulteração potencial.
4. Correlacione com observabilidade (logs/traces sanitizados) pelo mesmo
   correlation_id. Não tente recuperar valor redigido — ele não existe
   nos registros por desenho.

## Falhas de autenticação/autorização em massa

1. Confirme se é cliente legítimo com chave errada/expirada ou origem
   desconhecida (eventos de auth/autorização, sem credencial).
2. Se houver suspeita de vazamento: revogue/rotacione a chave primeiro
   (plano de rotação #121), depois investigue. Em ambiente strict, sem
   chave válida o sistema falha fechado — não relaxe o gate para
   "voltar ao ar".
3. Registre decisão e responsável no audit trail.

## Suspeita de segredo vazado

1. Trate como comprometido: revogar primeiro, rotacionar, depois
   limpar onde vazou (histórico de git exige troca do valor, não só
   apagar a linha).
2. Rode o scanner de vazamento (#95) — ele retorna regra + linha, nunca
   o valor.
3. Verifique logs/traces/respostas do período; redaction deveria ter
   mascarado, mas confirme.

## Decisão de governança inesperada (deny/require_approval)

1. Consulte o registro de decisões (#98): política, risco, principal,
   execution_id. Deny por tool desconhecida/ausência de política é o
   comportamento correto (deny-by-default).
2. Override só de `require_approval`, por segunda pessoa, com motivo;
   operação proibida nunca é overridável.
3. Receipt recusado (forjado/reutilizado/expirado) = investigar a origem
   antes de qualquer nova aprovação.

## Auditoria indisponível ou cadeia inválida

1. Falhas de registro são contadas no summary — se o contador sobe,
   trate como incidente de observabilidade, não como ruído.
2. Cadeia inválida: preserve o arquivo como evidência, não reescreva;
   abra investigação e considere os registros afetados não confiáveis.

## Revisão periódica

Revalidar esta documentação contra implementação e testes #99 a cada
mudança de boundary/política e renovar a declaração do gate
`src/security_docs/` (frescor máximo configurado, aprovador
independente). Documento desatualizado é bloqueador, não detalhe.
