# Pergunta aí PC — app nativo .exe (issue #259)

Decisão do Vagner (2026-12-13): PC on-premise é **aplicativo instalável
(.exe) com janela própria** — nada de abrir no navegador. Planilhas e
banco ficam **na máquina do cliente**; nada do conteúdo sobe para o
servidor do Vagner por padrão. SaaS é o app de celular na nuvem; a
extensão QR (#260) é outra coisa.

## O que este PR entrega (base mínima e honesta)

- `src/desktop/config.py` — configuração explícita do cliente PC:
  dados locais (`%LOCALAPPDATA%\PerguntaAi` no Windows, sobrescrevível
  por `PERGUNTA_AI_DATA_DIR`), API só em loopback (rede local só com
  `PERGUNTA_AI_DESKTOP_ALLOW_LAN=1` + aviso), contextos pessoal ×
  corporativo separados, cache de sessão separado da base persistente,
  papéis locais (dono/admin/membro/somente leitura; membro não apaga
  arquivo nem gerencia usuários) e validação de upload por formato e
  por limites configuráveis.
- `src/desktop/launcher.py` — sobe a API existente (`src.api.app:app`)
  só em loopback (porta efêmera), espera a API aceitar conexão e abre
  a **janela própria** (pywebview) já na tela real
  `/app/pergunta.html`. Bases locais (usuários, planilhas,
  aprendizado, pareamento) ficam na pasta de dados do cliente e são
  preservadas entre aberturas. Sem pywebview, falha com mensagem
  clara — nunca cai para o navegador. Ao fechar, apaga só o cache
  de sessão.
- `packaging/windows/pergunta-ai.spec` + `requirements-desktop.txt` —
  receita de empacotamento PyInstaller (sem console).

## O que NÃO está pronto (gaps honestos — não declarar .exe pronto)

- **O .exe ainda não foi buildado nem testado em Windows real.** Build
  e prova são no teste de instalação com o Vagner (#249): gerar
  `dist/PerguntaAi/PerguntaAi.exe`, instalar/abrir no PC dele, medir.
- **Limites padrão de upload não calibrados**: nascem `None` de
  propósito (sem número inventado); valores finais maiores que o SaaS
  só após medição em PC real (#249). Configurar via
  `PERGUNTA_AI_DESKTOP_MAX_FILE_BYTES` / `_MAX_FILES` /
  `_MAX_TOTAL_BYTES` já muda o comportamento sem recompilar.
- Login local offline, hash de senha, recuperação, auditoria,
  indexação em segundo plano com progresso/cancelar, pasta local com
  reindexação incremental, criptografia em repouso, backup/exportação
  e exclusão com índices: escopo da #259 ainda a implementar sobre
  esta base (dependências #208–#211, #199, telas #257).
- Assentos de máquina/acessos pagos e paywall fail-closed são decisão
  do servidor (#209/#255): o cliente PC nunca se auto-libera; PC ou
  acesso adicional = pago adicional, preços só com aprovação dele.
- Assinatura de código, instalador e atualizações com aviso (#276):
  etapas futuras; nenhum custo/certificado sem aprovação do Vagner.

## Build (quando for a hora, em Windows)

```powershell
pip install -r requirements.txt -r requirements-desktop.txt
pyinstaller packaging/windows/pergunta-ai.spec
```

Fixar (pin) as versões de `requirements-desktop.txt` só depois desse
build provado.

## Artes aplicadas (2026-12-16)

A receita `pergunta-ai.spec` materializa `pergunta-ai.ico`, splash e imagens do instalador de `assets/branding/exe/` (hash conferido), usa o ícone oficial e o nome Pergunta aí no executável e inclui nos dados do pacote o `frontend/` completo (telas reais, manifest e service worker) e as artes oficiais `app`+`exe` com manifesto. Build Windows real segue pendente (#249): gerar no PC do Vagner, instalar/abrir, parear o iPhone e medir. Detalhe em `docs/artes-aplicadas.md`.
