# Authentication & Authorization UI (issue #104)

Camada de autenticação/autorização da UI sobre o Application Shell
(#102) e o API Client Layer (#103). O backend (V1.30) é a única
autoridade: a UI reflete identidade e escopos declarados pelo backend,
protege rotas para UX e reage a 401/403 — nunca duplica políticas de
autorização nem decide acesso sozinha.

## Modelos

- **Authentication State**: `unknown → initializing →
  unauthenticated | authenticating → authenticated | expired`,
  mais `logging-out` e `error`. Transições previsíveis, sempre via
  `frontend/auth.js` (`createAuthManager`).
- **User Identity**: apenas `id`, `displayName`, `email` e `roles`
  (allowlist). Qualquer campo com aparência de segredo vindo do
  provedor é descartado, nunca armazenado nem renderizado.
- **Session**: identidade + escopos declarados (`read`, `execute`,
  `admin`) + `expiresAt` quando o backend declara. Sem declaração,
  nada é inventado: sem provedor/sessão, o estado é
  honestamente `unauthenticated`.

## Modos (`authMode` na configuração externalizada)

| Modo | Uso | Credencial |
|---|---|---|
| `session` (padrão) | on-premise | cookie `httpOnly` do servidor; JS nunca vê a credencial |
| `api-key` | transição enquanto o backend só oferece API key | chave digitada fica só em closure na memória, injetada como `X-API-Key` por requisição, apagada em logout/401/expiração |
| `oidc` | SaaS | redirect ao provedor (OIDC + PKCE); tokens ficam com provedor/backend |

Nenhum segredo vai para o bundle, para `config.json`, para a URL ou
para storage do navegador. O provedor de sessão/OIDC é injetado pela
implantação (`window.__AUTH_PROVIDER__`); enquanto o backend não
publicar endpoints de sessão, nenhum endpoint é inventado aqui.

## Fluxo

1. Inicialização: shell carrega a configuração, cria o auth manager,
   restaura a sessão (`initializing`) e só então resolve a rota.
2. Login: view acessível (`#/login`) com formulário quando aplicável
   (campo de chave mascarado em `api-key`, com ajuda textual), estado
   de carregamento, erro genérico em `role="alert"` e retorno à rota
   interna originalmente pedida (sem open-redirect: só nomes de rota
   conhecidos).
3. Rotas protegidas: Consulta exige `execute`; Execução/Histórico
   exigem `read`; Status do sistema e login são públicos. Guard
   redireciona não autenticado/expirado para login (expirado passa
   pela view `unauthorized`) e autenticado sem escopo para
   `forbidden`. Navegação é permission-aware (itens sem escopo ficam
   ocultos e fora da ordem de tabulação) — UX, não segurança.
4. API Client: o auth manager é o provedor do cliente (#103) —
   `getAuthState`, `getAuthHeaders` e handlers distintos de 401/403.
   `correlation_id`/`execution_id` são preservados no contexto.
5. **401 ≠ 403**: 401 invalida a sessão (limpa identidade, escopos e
   credencial em memória) e vai ao login; 403 mantém a sessão e
   mostra a view `forbidden`.
6. Expiração: verificada em guard, escopo e injeção de header; sessão
   vencida vira `expired` e pede novo login.
7. Logout: estado `logging-out`, chamada ao provedor quando existe e
   limpeza local sempre — mesmo se o provedor falhar.

## Acessibilidade

Labels ligados aos campos, ajuda via `aria-describedby`, erro com
`role="alert"`, foco gerenciado pelo shell, identidade exibida só via
`textContent`, alvos e contraste do design system (#101/#102).

## Lacuna honesta

O backend atual autentica por API key e não publica endpoints de
sessão/login/OIDC. Esta entrega implementa a camada completa da UI
com provedor injetável; ligar sessão `httpOnly`/OIDC de verdade
depende desses endpoints e da validação na integração — o gate
declarado em `src/ui_auth/` registra essa evidência sem afirmar que
ela já existe.
