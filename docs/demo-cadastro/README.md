# Cadastro completo e demonstração (gaps #346)

Decisão do dono em 2026-12-21: demonstração gratuita de **15 dias**,
**3 uploads**, **30 perguntas**, arquivo de até **30 MB** no PC e no
celular, **1 acesso** e **1 celular pareado**. Preços-base aprovados
não mudam; cobrança real segue sem gateway, sem conta e sem gasto.

## Cadastro completo

Tela `/app/pergunta.html` e `POST /api/v1/auth/register` com nome,
tipo de conta (pessoal/empresa), empresa (opcional para pessoal,
obrigatória para empresa), conta, e-mail, senha e confirmação e
aceite de termos de uso e política de privacidade. A validação é do
servidor; a tela apenas antecipa o erro. Senha continua somente como
PBKDF2 com salt; nenhum dado sensível vai para log ou resposta.

Cadastro aberto (`LLM_ALLOW_OPEN_REGISTRATION=1`) exige o cadastro
completo, nunca reivindica conta existente e inicia a demonstração
da conta no cadastro. Conta em demonstração tem 1 acesso: segundo
usuário é recusado com mensagem clara.

## Migração / grandfathering honesto

Contas anteriores a esta camada (provisionadas por operador ou chave
da conta, sem perfil completo) **não** ganham contadores novos e não
são bloqueadas: seguem grandfathered, sem registro de demonstração.
Somente conta nova criada com cadastro completo entra na
demonstração. Arquivo de usuários antigo, sem a chave `demos`, é
lido normalmente; registro de demonstração malformado falha fechado
(503), nunca vira acesso liberado.

## Contadores e limites

Contadores por conta, atômicos no mesmo armazenamento de usuários
(JSON 0600, trava única), isolados entre contas:

- Upload: arquivo é validado (tipo, conteúdo, 30 MB, 20.000 linhas,
  50 colunas) **antes** de reservar o crédito; upload recusado não
  consome. A reserva é atômica e devolvida se a gravação falhar.
  **Excluir planilha não devolve crédito** (devolver permitiria
  abuso por exclusão e reenvio).
- Pergunta: conta somente pergunta respondida (app, acompanhante
  pareado e `/api/v1/ask` com sessão da própria conta). Pergunta
  recusada — sem base, limite ou expiração — não consome.
- Expiração: após 15 dias, upload e pergunta respondem 403 com
  mensagem clara; login e tela de uso continuam acessíveis.
- Celular: convite/aprovação de segundo aparelho pareado é recusado
  na demonstração; revogar o atual libera parear outro. Contas
  grandfathered não ganham esse limite novo.
- Uso restante: `GET /api/v1/auth/demo`, campo `demo` em
  cadastro/login/`/me`/upload/pergunta e seção "Sua demonstração"
  na tela.

## Arquivo de 30 MB com segurança

Limites declarados: 30 MB por arquivo, 20.000 linhas, 50 colunas,
célula de até 2.000 caracteres. O corpo é lido em partes com teto
(middleware de segurança libera 30 MB somente na rota de upload;
JSON e demais rotas seguem nos tetos anteriores), CSV é lido de
forma incremental parando no limite de linhas, XLSX valida pacote
real (`[Content_Types].xml` + `xl/workbook.xml`), número de membros
e tamanho descompactado (90 MB). Erro de limite é claro e não
consome crédito. Persistência segue instância única; multi-instância
exige banco compartilhado (gap já registrado).
