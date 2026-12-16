# ADR-019-055 — Authentication & Authorization UI

- Status: proposto (staging da issue #104, aguardando integração)
- Contexto: arquitetura #101, Application Shell #102, API Client
  #103; contrato público V1.29; segurança V1.30; SaaS e on-premise.

## Decisão

1. Um único auth manager vanilla (`frontend/auth.js`) concentra
   estado de autenticação, identidade, sessão, guards de rota,
   visibilidade permission-aware e reação a 401/403. Componentes
   nunca tratam credencial por conta própria.
2. Backend é a fonte da verdade. Escopos e identidade só existem se
   o backend declarar; guards e navegação são UX e o 401/403 do
   backend sempre vence. Nenhuma política de autorização é duplicada
   no frontend além do mapa rota→escopo do contrato público.
3. Três modos: `session` (cookie `httpOnly`, padrão on-premise),
   `api-key` (transição; chave só em memória/closure, apagada em
   logout/401/expiração) e `oidc` (SaaS, redirect + PKCE). Nenhum
   segredo em bundle, configuração, URL ou storage do navegador.
4. 401 e 403 têm comportamentos distintos: 401 limpa a sessão e vai
   ao login; 403 mantém a sessão e mostra `forbidden`. Retorno pós-
   login aceita só nomes de rota internos conhecidos.
5. Provedor de sessão/OIDC é injetado pela implantação; enquanto o
   backend não publicar esses endpoints, a UI fica honestamente não
   autenticada em vez de inventar contrato.
6. Gate declarado em `src/ui_auth/` registra evidência da entrega;
   ready não prova segurança de uma implantação nem existência de
   endpoints de sessão.

## Consequências

- Login/sessão reais dependem de endpoints do backend (sessão
  `httpOnly` ou OIDC); a UI já está pronta para ligá-los sem mudar
  shell nem API client.
- No modo `api-key`, recarregar a página exige digitar a chave de
  novo — custo aceito para nunca persistir credencial no navegador.
