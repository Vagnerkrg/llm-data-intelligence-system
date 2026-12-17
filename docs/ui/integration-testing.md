# UI Integration Test Suite — estratégia (#112)

Suíte cross-layer que valida a integração entre os componentes da UI
(#101–#111), o API Client, o contrato API/UI (V1.29), Authentication e
Authorization (V1.30) e os principais fluxos cognitivos apresentados
pela interface. A UI continua uma camada de apresentação desacoplada:
nenhum teste acessa backend interno, banco ou regra de negócio.

## Onde vive

- `tests/test_ui_integration/test_ui_integration.py` — cenários de
  integração executando as camadas reais do frontend sob Node, checks
  estáticos de shell/acessibilidade/responsivo e o gate declarado.
- `tests/test_ui_integration/fixtures.js` — fixtures do contrato
  público e mocks determinísticos: transporte falso (só responde às
  rotas declaradas pelo API Client), provider de autenticação mock e
  payloads de execution, cognitive state, trace, memory, knowledge,
  learning, evolution e history. Sem rede e sem credencial real.

## Fluxos cobertos

1. **Execução completa**: Query UI → API Client → `POST /ask` →
   `execution_id` → Execution Dashboard → Cognitive Trace →
   Memory/Knowledge → Learning → Evolution → History, com propagação
   de `execution_id` e `correlation_id` conferida em cada leitura.
2. **Falha**: API Error → mapeamento (#111) → estado de erro da UI →
   retry limitado; 400/401/403/404/422/429/5xx, rede e timeout com
   copy segura e distinta (401 ≠ 403, timeout ≠ erro de servidor).
3. **Autenticação**: não autenticado → rota protegida → login;
   sessão autenticada → recurso protegido.
4. **Autorização**: allow mantém o fluxo; deny vira estado 403 sem
   derrubar a sessão; 401 limpa a sessão.
5. **Estados**: loading, empty, partial (mantém dados), unavailable
   e error são distintos; retry tem teto e `ask()` nunca repete
   (não duplica execução); GET idempotente repete com limite.
6. **Contrato**: payload fora do contrato vira erro `contract`,
   nunca dado adivinhado; segredo em payload é rejeitado; history
   sem endpoint de listagem declarado é `unavailable` honesto.
7. **Proteção de dados**: conteúdo sensível e e-mails das fixtures
   não aparecem nos estados das views; nenhuma camada usa
   `innerHTML`, storage ou `fetch` direto (só o API Client).
8. **Acessibilidade/responsivo (estático)**: ordem de scripts do
   shell, skip link, landmarks, `aria-current`/`aria-live`,
   breakpoints 480/768/1024, foco visível e `prefers-reduced-motion`.

## Limites honestos

A suíte roda offline com mocks: ela não prova backend ao vivo,
navegador real, leitor de tela ou dispositivo responsivo. Essas
validações continuam pendentes de integração e só podem ser
declaradas no gate (`src/ui_integration/`) com evidência fresca e
aprovador independente. Gate vazio = `insufficient data`.

## Como rodar

```bash
python -m unittest tests.test_ui_integration.test_ui_integration
python scripts/ui_integration_report.py  # exit 0 só se ready
```
