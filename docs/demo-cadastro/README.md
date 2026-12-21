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

## Respostas guardadas somente na nuvem paga

Decisão comercial do dono em 2026-12-21: **respostas guardadas
apenas na nuvem paga**. A resposta é exibida na sessão para provar
valor; histórico/respostas salvas, busca posterior, sincronização
entre aparelhos e exportação completa exigem nuvem paga e
consentimento explícito para subir dados/respostas ao servidor
particular/nuvem. Demonstração e uso local não prometem histórico
persistente — a tela avisa que fechar/encerrar a sessão pode perder
a resposta não salva.

Nesta fase gratuita não há upload real para nuvem paga nem cobrança:
`src/answer_history/policy.py` é a trava fail-closed
(`save_answer` sempre recusa; `can_save_answers` exige plano de
nuvem paga + consentimento). Contadores da demonstração e metadados
da conta não são respostas salvas; aprendizado isolado consentido
segue sem guardar o texto das respostas. Quando a nuvem paga
existir, com aprovação do dono: consentimento revogável, isolamento
por conta, cifragem em trânsito/repouso, exclusão pelo titular e
retenção declarada (LGPD).

## Bloqueios compreensíveis e dono/administrador

O dono testa primeiro como usuário normal da demonstração: cada
bloqueio diz o limite atingido, o uso restante e o plano/adicional
necessário (uploads/perguntas excedentes, arquivo acima de 30 MB,
demonstração expirada, nuvem/respostas salvas/histórico/exportação,
usuários e celulares extras), sem vazar dados de outra conta.

Papel de dono/administrador é separado do cliente comum, sem senha
fixa no código e sem segredo em chat/log. Provisionamento somente
por configuração segura do servidor/instalação local:
`python scripts/provision_admin.py` (senha sem eco, arquivo 0600 só
com salt+PBKDF2, apontado por `LLM_ADMIN_CONFIG_FILE`) ou variáveis
`LLM_ADMIN_EMAIL` + `LLM_ADMIN_PASSWORD_PBKDF2`. Sessão própria
revogável de 4 horas, cookie HttpOnly, rate limit de login e
auditoria de ações administrativas sem senha/token/dado de cliente.
Nesta fase o admin é de sistema/ferramentas (agregados e limites):
não lê planilhas/respostas de clientes nem fura isolamento; qualquer
ação futura sobre conta de cliente exige desenho explicitamente
autorizado, mínimo e auditado.

## Lista de clientes, injeção e atualizações no servidor próprio

Lista de clientes cadastrados somente para o dono/administrador
(`GET /api/v1/auth/admin/clients`, busca literal limitada e
paginação até 100): apenas nome, empresa, e-mail, tipo, plano/demo,
datas, uso/limites e status — nunca senha/hash/token/planilha/
resposta. Acesso auditado sem registrar o termo buscado; cliente
comum recebe 401. Retenção/exclusão seguem LGPD com o titular.

Segurança de login/cadastro: persistência atual é JSON atômico
0600 (sem SQL nesta camada; onde houver SQL, consultas
parametrizadas), validação estrita de conta/e-mail/nome/empresa
(sem `<`/`>` nem controles), limites de tamanho/tipo, rate limit,
erros genéricos e anti-enumeração. Busca admin trata o termo como
texto literal. Tela usa `textContent` (sem HTML do cliente), conta
não vira caminho de arquivo (hash) e isolamento por conta é
testado com tentativas sintéticas de injeção.

Atualizações publicadas primeiro no servidor próprio do dono, para
teste e distribuição controlada: manifesto com versão, SHA-256,
assinatura, canal `own_server`, aprovação dele e rollback
(`src/updates/policy.py`, fail-closed), sobre o canal já declarado
em `src/updates/engine.py`. Distribuição pública **não** está
pronta sem assinatura real, integridade, rollback e prova. A nuvem
desta fase de teste é o servidor próprio (Moto G7), sem exposição
pública insegura, sem promessa de nuvem comercial, com dados
isolados, backup e limites do aparelho declarados.


## Ordem confirmada e próximos gaps

Ordem do dono em 2026-12-21: (1) finalizar/testar o `.exe` como
cliente normal na demonstração; (2) depois, tela de administração
do produto (clientes, planos/valores, limites, promoções
temporárias como liberar 200 MB ou mais uploads, melhorias e
liberação de atualizações, com auditoria e segurança) — a base
segura de dono/lista desta etapa não é o painel completo, que fica
como próximo gap imediato após o `.exe` testado; (3) efeitos
decorativos sazonais somente depois do produto testado/funcionando
e início das vendas, futuramente em seção/pasta própria de efeitos
decorativos no repositório para testar. Tema sazonal **não** entra
nesta etapa.
