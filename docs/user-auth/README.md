# Cadastro/login de usuário com sessão (gaps #346)

Camada acima da autenticação por chave de conta (#368): cada
usuário pertence a uma conta e a sessão dele só autoriza aquela
conta — no aprendizado isolado e no `POST /api/v1/ask` com
`X-Account-Id` + `X-Client-Context`. Cruzar conta continua 403;
chave global/readonly/de outra conta continua negada onde já era;
sem sessão, vale exatamente a regra anterior (incluindo o modo
legado sem `LLM_ACCOUNT_API_KEYS`).

## Rotas

- `POST /api/v1/auth/register` `{account, email, password}` —
  cadastro **fechado por padrão** para ninguém reivindicar a conta
  de outro cliente: exige a chave da própria conta (com
  `LLM_ACCOUNT_API_KEYS` configurado), a chave global execute
  (modo legado) ou sessão válida da mesma conta. Cadastro aberto
  só com opt-in explícito do servidor
  (`LLM_ALLOW_OPEN_REGISTRATION=1`), para a etapa de convites/beta.
  Duplicidade responde 409 genérico, sem confirmar se o e-mail
  existe. Senha: 10–256 caracteres.
- `POST /api/v1/auth/login` `{email, password}` — erro genérico
  401 (e-mail inexistente e senha errada são indistinguíveis,
  inclusive no custo de verificação). Sucesso devolve cookie
  `pa_session` **HttpOnly + SameSite=Lax**; `Secure` quando a
  requisição é HTTPS ou com `LLM_SESSION_COOKIE_SECURE=1` (atrás
  de proxy/TLS, defina `=1`; em HTTP local/beta o cookie vai sem
  `Secure` para o login funcionar, o que só é aceitável em rede
  privada/local). O token nunca vai no corpo da resposta nem em
  log. Apps não-navegador podem reenviar o valor do cookie no
  header `X-Session-Token`. Limite básico de login por
  (IP, e-mail), janela de 1 minuto, instância única.
- `POST /api/v1/auth/logout` — revoga a sessão no servidor e
  apaga o cookie; reusar o token depois recebe 401.
- `GET /api/v1/auth/me` — usuário/conta da sessão válida.
- `POST /api/v1/auth/password-reset/request` `{email}` —
  recuperação de senha com resposta genérica idêntica (202)
  exista ou não o e-mail, inclusive formato inválido, com custo
  de verificação equivalente e limite básico por (IP, e-mail).
  O token opaco só sai pelo canal de entrega configurado no
  servidor (callback registrado em código +
  `LLM_PASSWORD_RESET_DELIVERY_ENABLED=1`); sem canal aprovado,
  nenhum token é emitido (fail-closed) e a resposta continua
  genérica. Token nunca aparece em resposta ou log; falha de
  entrega invalida o token emitido.
- `POST /api/v1/auth/email-verification/request` `{email}` —
  verificação de e-mail com resposta genérica idêntica (202)
  exista ou não o e-mail, já verificado ou não, com limite
  básico por (IP, e-mail). O token opaco só sai pelo canal de
  entrega configurado no servidor (callback registrado em
  código + `LLM_EMAIL_VERIFICATION_DELIVERY_ENABLED=1`); sem
  canal aprovado, nenhum token é emitido (fail-closed) e a
  resposta continua genérica. Falha de entrega invalida o
  token. Cadastro, login e `/me` expõem `email_verified`.
- `POST /api/v1/auth/email-verification/confirm` `{token}` —
  marca o e-mail como verificado. Token expirado, usado ou
  inválido responde o mesmo erro genérico. Limite básico por IP.
  A exigência de e-mail verificado para login/sessão é
  **opt-in do servidor** (`LLM_REQUIRE_EMAIL_VERIFICATION=1`) e
  vem **desligada por padrão** para não trancar o beta atual:
  desligada, o estado é registrado sem bloquear; ligada,
  usuário não verificado não autentica nem usa sessão (401
  genérico). Ligar em produção multi-cliente é decisão do dono
  após existir provedor de entrega aprovado.
- `POST /api/v1/auth/password-reset/confirm`
  `{token, new_password}` — troca a senha (mesmo PBKDF2/salt),
  revoga todas as sessões e todos os tokens pendentes do
  usuário. Token expirado, usado ou inválido responde o mesmo
  erro genérico; senha fora de 10–256 caracteres responde 422
  sem consumir o token. Limite básico por IP.

## Armazenamento e segurança

- Senha apenas como PBKDF2-HMAC-SHA256 com salt aleatório por
  usuário (600 mil iterações por padrão;
  `LLM_USER_AUTH_PBKDF2_ITERATIONS` ajusta, mínimo 1.000),
  comparação em tempo constante, stdlib apenas.
- Token de sessão opaco aleatório, guardado no servidor apenas
  como SHA-256, com expiração (`LLM_SESSION_TTL_SECONDS`, padrão
  12 h) e revogação no logout.
- Token de recuperação opaco aleatório, guardado apenas como
  SHA-256, expiração curta (`LLM_PASSWORD_RESET_TTL_SECONDS`,
  padrão 60 min, intervalo aceito 5 min–24 h; malformado falha
  fechado), uso único e invalidação dos anteriores ao emitir
  novo.
- Token de verificação de e-mail opaco aleatório, guardado
  apenas como SHA-256, expiração
  (`LLM_EMAIL_VERIFICATION_TTL_SECONDS`, padrão 24 h, intervalo
  aceito 5 min–7 dias; malformado falha fechado), uso único e
  invalidação dos anteriores ao emitir novo. Estado
  `email_verified`/`email_verified_at` persistido no mesmo JSON
  atômico, com compatibilidade com arquivos anteriores.
- Persistência JSON atômica local em `LLM_USER_AUTH_DIR` (padrão
  `data/user-auth`, arquivo 0600), mesmo padrão do aprendizado
  isolado. Arquivo corrompido ou configuração malformada falha
  fechado (503), nunca vira acesso liberado.

## Limites restantes (próximos gaps)

- Persistência de **instância única**: multi-instância exige
  banco compartilhado antes de vender SaaS multi-cliente.
- Recuperação de senha e verificação de e-mail implementadas,
  mas **sem provedor de e-mail real ligado**: contratar/ligar
  um canal de entrega exige aprovação do dono (custo/conta) e
  é gap posterior. Até lá, as solicitações respondem genérico
  e não emitem token, e a exigência de e-mail verificado fica
  desligada por padrão.
- Sem MFA e sem convite por link — cadastro aberto continua
  opt-in do servidor até existir fluxo de convite.
- Limitadores de login/recuperação básicos em memória; produção
  pede limitador distribuído e alerta de abuso.
- Telas de login/cadastro ligadas a estas rotas ainda são gap de
  UI; o `.exe`/QR e o teste final do dono seguem pendentes.
