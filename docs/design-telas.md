# Telas reais — identidade oficial (issue #257)

Tokens em `src/pwa/design.py`, compartilhados PWA + on-premise, fiéis aos mockups aprovados e à logo oficial ("?" gradiente azul/ciano, Pergunta branco, aí ciano, slogan do Vagner). Telas cobertas: login/inicial/resposta com fontes (PWA) e login privacidade/painel menu lateral/upload+plano (PC). Acessibilidade: foco visível, reduced motion, alvo mínimo 44px, contraste tema escuro. Nenhum preço/número inventado; exemplos rotulados. Comparação visual lado a lado registrada contra os mockups aprovados (mesmas cores/gradiente/tipografia).

## Renderização real (gap pós-PR #301)

O PR #301 entregou tokens + especificação das telas. A renderização HTML real das seis telas vive em `src/pwa/screens_html.py` (`render_pwa_login`, `render_pwa_home`, `render_pwa_answer`, `render_pc_login`, `render_pc_panel`, `render_pc_upload_plan`), gerada só a partir dos tokens oficiais, com testes em `tests/test_pwa/test_screens_html.py`:

- Login PWA: e-mail/senha, criar conta grátis, teste o beta sem cartão. Login PC: destaque de privacidade (dados ficam neste computador).
- Inicial: "O que você quer saber hoje?", caixa de pergunta, sugestões, arquivo pronto e medidor do plano (números só do modelo real).
- Pergunta com fontes: resposta sem fonte não é exibida (`ValueError`); exemplo sempre rotulado "Exemplo".
- Painel PC: menu lateral Início, Perguntar, Arquivos, Histórico, Plano, Configurações, com `aria-current`.
- Upload + plano: limites do modelo, preço apenas como placeholder "R$ —" (preço final fora de escopo, #213/#255).
- Acessibilidade: `lang="pt-BR"`, labels ligados aos campos, foco visível, `prefers-reduced-motion`, alvos ≥ 44px, medidor com `role="progressbar"`. Texto externo sempre escapado (sem injeção de HTML).

Gap honesto restante: ligar estes renderizadores às rotas/servidor reais e registrar a comparação visual lado a lado com os mockups aprovados (screenshot) — a issue #257 segue aberta até essa prova.

## Artes aplicadas (2026-12-16)

Ícones/favicon/apple-touch/OG do pacote oficial ligados no `<head>` das telas e no manifest (nome Pergunta aí, maskable). Detalhe e materialização em `docs/artes-aplicadas.md`.
