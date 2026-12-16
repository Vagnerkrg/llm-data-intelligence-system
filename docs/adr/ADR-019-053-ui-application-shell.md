# ADR-019-053 — UI Application Shell estático sem build

Status: proposto (staging, issue #102; conferir numeração na integração)

## Contexto

A #101 definiu arquitetura de UI e Design System. A #102 pede o
Application Shell: header, navegação, área principal, status global,
rotas principais com placeholders, estados globais, configuração
externalizada e baseline de acessibilidade — desacoplado do backend,
sem segredo no frontend, compatível com SaaS e on-premise (sem
orçamento para nuvem paga; on-premise pode rodar offline).

## Decisão

Shell em HTML/CSS/JS vanilla, sem framework e sem etapa de build:

- Hash routing para as 4 rotas principais, fallback para a rota
  padrão e página not-found dentro do shell.
- CSS consumindo os tokens da #101 (`frontend/design-system/
  tokens.css`), com fallbacks espelhando os mesmos valores enquanto a
  #101 não integra — nenhuma paleta nova.
- Configuração externalizada (`__APP_CONFIG__` ou `config.json`),
  validada em runtime: `apiBaseUrl` relativo/https sem credenciais e
  rejeição dura de qualquer chave com aparência de segredo.
- Estado global único e previsível; renderização só com
  `textContent`/nós DOM (sem `innerHTML` dinâmico); error boundary
  com mensagem genérica.
- Gate de evidência declarada `src/ui_shell/` no padrão das issues
  anteriores (fail-closed, "insufficient data" sem declaração).

## Consequências

- Mesmo artefato serve SaaS e on-premise/offline; zero custo de
  toolchain e zero dependência externa em runtime.
- Páginas futuras (consulta, execução, histórico, status) entram como
  módulos sobre o shell; se um dia um framework for adotado, rotas,
  tokens e contratos de estado já estão definidos e testados.
- Placeholders não exibem dados inventados; integração com a API é
  trabalho das issues de página, via API Client.
