# UI Application Shell (issue #102)

Estrutura base da UI sobre a arquitetura e o Design System da #101.
Shell estático, sem dependências e sem build: funciona offline na
versão on-premise e como frontend estático no SaaS.

## Estrutura

```text
frontend/
├── index.html            # shell: header, navegação, main, status area
├── app.css               # layout/componentes consumindo tokens da #101
├── app.js                # router, estado global, config, error boundary
├── config.example.json   # configuração externalizada (sem segredos)
└── design-system/        # tokens da #101 (mergeados no PR #343)
```

## Shell

- **Header**: nome da aplicação, badge de ambiente, botão de menu
  (telas estreitas, `aria-expanded`/`aria-controls`).
- **Navigation**: Consulta, Execução, Histórico, Status do sistema;
  rota ativa com `aria-current="page"` (nunca só cor). Em telas
  ≤768px vira painel recolhível.
- **Main Content / Page Container**: landmark `main` focável, largura
  máxima de leitura, placeholders por rota.
- **Status Area**: status global textual + indicador, e loading global
  com `aria-live="polite"`.
- **Alertas**: erro global (`role="alert"`) e notificação
  (`aria-live="polite"`), sempre via `textContent` — nunca HTML
  dinâmico.

## Rotas

Hash routing (`#/query`, `#/execution`, `#/history`,
`#/system-status`): sem reescrita de servidor, igual no on-premise e
no SaaS. Hash vazio cai na rota padrão (fallback); rota desconhecida
mostra a página **Página não encontrada** dentro do shell. Novas
páginas entram na tabela de rotas sem alterar a estrutura do shell.

## Estado global

Objeto único e previsível (`config`, `route`, `loading`, `error`,
`notification`, `navOpen`) com funções dedicadas de transição.
Loading/erro/notificação são globais; estado de página fica na página.

## Configuração

Externalizada: `window.__APP_CONFIG__` injetado pelo host ou
`config.json` ao lado do shell (ver `config.example.json`).
`apiBaseUrl` relativo por padrão (mesmo build nos dois modelos) ou
`https://`, nunca com credenciais embutidas. **Qualquer chave com
aparência de segredo (`secret`, `token`, `api_key`, …) é rejeitada** e
a aplicação cai para os valores padrão com aviso — nenhum secret pode
existir no frontend. Ambiente ∈ development/testing/staging/production.

## Acessibilidade (baseline)

HTML semântico e landmarks, skip link, foco visível, alvos ≥44px,
`aria-current`/`aria-live`/`role="alert"`, foco no `main` ao trocar
de rota, `Esc` fecha menu/alertas, `prefers-reduced-motion`, layout
responsivo nos breakpoints da #101 (480/768/1024/1280) e aviso
`<noscript>`. Estado nunca comunicado só por cor.

## Segurança e limites honestos

- Sem acesso a banco ou componentes internos; comunicação futura só
  pelo API Client sobre contratos públicos (V1.29), com autenticação
  conforme V1.30 — nenhuma credencial no bundle, storage ou URL.
- Error boundary mostra mensagem genérica, sem stack nem detalhe
  interno.
- Placeholders não inventam dados: Status do sistema só mostrará
  estado real quando a API for integrada em issue própria.
- Gate declarado em `src/ui_shell/` (`/api/v1/ui-shell/*`, CLI
  `scripts/ui_shell_report.py`): vazio = "insufficient data"; ready
  exige os 46 tópicos da issue com evidência, validações
  #101/V1.29/V1.30 declaradas, aprovação independente e frescor.
  Ready não prova que uma UI implantada é acessível ou segura.
