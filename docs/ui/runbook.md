# UI Runbook (V1.31, #113)

## Subir a UI localmente
Servir a pasta `frontend/` como estático (sem build, sem dependências;
funciona offline on-premise e em SaaS). Configurar a partir de
`frontend/config.example.json`: `apiBaseUrl` relativo ou HTTPS sem
credenciais; qualquer chave com aparência de segredo é rejeitada.

## Diagnóstico rápido
- **Tela de login / 401**: sessão ausente ou expirada; a UI limpa a
  sessão e volta ao login preservando a rota interna. Verificar o
  provedor de sessão da implantação (backend ainda não publica
  login/OIDC).
- **403**: autenticado sem escopo; sessão é mantida. Conferir escopos
  declarados pelo backend (read/execute) — a UI não concede acesso.
- **History unavailable**: esperado enquanto o backend não publicar
  listagem de execuções; não é erro da UI.
- **Erro de contrato**: resposta fora do contrato público; registrar
  `correlation_id` exibido e investigar o backend — a UI nunca
  adivinha dado.
- **Timeout ≠ erro do servidor**: retry manual limitado apenas em
  leitura; `ask()` nunca repete para não duplicar execução.
- **Partial**: refresh falhou mas dados anteriores seguem visíveis e
  rotulados; usar refresh manual.

## Segurança
Nunca colocar segredo em config/bundle/URL/storage. Suspeita de
vazamento: tratar com urgência, revogar a credencial no backend e
registrar o `correlation_id` — a UI não exibe nem guarda o valor.

## Antes de declarar prontidão
Rodar a suíte de integração (#112) + suíte completa, validar contra
backend real, teclado/leitor de tela e responsivo, e só então declarar
cobertura no gate `src/ui_docs/` com aprovador independente.
