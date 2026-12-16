# Design System — LLM Data Intelligence System (issue #101)

Tokens em `frontend/design-system/tokens.css` e `tokens.json`,
espelhando `src/ui_architecture/tokens.py` (teste falha se divergir).
Paleta clara, contraste de texto WCAG 2.2 AA (≥ 4.5:1) verificado
por teste. Sem fonte externa: pilha do sistema (custo zero, funciona
on-premise offline).

## Tipografia

Família do sistema; mono só para código/ids. Escala: caption 12,
body 16, lead 18, h3 20, h2 24, h1 32 px; altura de linha 1.5.
Hierarquia da informação: resposta > estado > detalhe técnico.

## Espaçamento e grade

Base 4 px: 4, 8, 12, 16, 24, 32, 48. Grade 12 colunas (desktop) /
4 (mobile), calha 24/16 px, conteúdo máximo 960 px nas páginas de
leitura. Raios: 6/10/16/pill.

## Semântica de cor

| Estado | Uso | Nunca |
|---|---|---|
| success | concluído, saudável | decorativo |
| warning | atenção, em andamento longo | erro |
| error | falha, ação destrutiva | aviso leve |
| neutral | fila, inativo, metadado | destaque |
| active | etapa atual, seleção | sucesso |
| disabled | indisponível (com motivo acessível) | texto comum |
| info | orientação, vazio | alerta |

Estado nunca é só cor: sempre texto e, no pipeline, símbolo
(✓ concluído, ● ativo, ✕ falhou).

## Componentes

- **Button**: primary (ação principal, uma por região), secondary,
  ghost, danger (destrutiva, com confirmação). Altura ≥ 44 px;
  disabled mantém foco explicável via `aria-disabled` quando o
  motivo importa.
- **Input**: text, search, textarea, select, checkbox; label sempre
  visível, dica e erro ligados por `aria-describedby`, erro em texto
  (não só borda vermelha).
- **Card**: default, elevated, outlined, status (borda semântica +
  badge). Título como heading na hierarquia da página.
- **Status indicator / badge**: pill com texto do estado; cor é
  reforço.
- **Alert**: info/success/warning/error; `role="status"` para
  informação, `role="alert"` só para erro que exige atenção.
- **Dialog**: foco preso, Esc fecha, foco retorna a quem abriu;
  confirmação destrutiva nomeia o objeto afetado.
- **Table**: `caption`, `th scope`, ordenação anunciada; no mobile
  vira lista de cartões sem perder cabeçalhos.
- **Timeline / trace**: lista ordenada de etapas com conector,
  duração e confiança quando existirem; expansível por etapa.
- **Loading**: skeleton no formato final + texto de status;
  spinner só em ação curta dentro de botão.
- **Error/empty**: mensagem simples, próximo passo e código da
  execução quando houver; vazio convida à primeira ação.
- **Navigation**: principal com `aria-current="page"`, skip link,
  breadcrumbs só quando houver profundidade real.
- **Execution status**: badge + pipeline cognitivo + tempo decorrido
  declarado pelo backend.
- **Cognitive pipeline**: etapas em ordem com estado textual;
  detalhe (trace, memória, conhecimento, aprendizado, evolução) em
  painéis expansíveis — divulgação progressiva.

## Responsivo

Breakpoints 480/768/1024/1280 px. Abaixo de 768 a navegação vai
para o topo e cartões empilham; alvos ≥ 44 px em qualquer largura;
zoom de 200% sem perda de conteúdo ou rolagem horizontal.

## Acessibilidade

Baseline WCAG 2.2 AA (ver `architecture.md`): foco visível com
token `--color-focus`, contraste verificado, movimento reduzido
respeitado, teclado completo, leitores de tela com landmarks e
`aria-live` educado para progresso.

O shell em `frontend/preview/index.html` demonstra estes padrões
sem chamar a API e sem nenhum campo de credencial.
