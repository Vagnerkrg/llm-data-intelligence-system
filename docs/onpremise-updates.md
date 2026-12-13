# Atualizacao de versao instalada e migracao local (issue #210)

On-premise instalado na maquina do cliente (Plano de Produto
aprovado): atualizar a versao sem perder o banco local do cliente,
que e persistente e aprende com o uso.

- Plano de atualizacao: cadeia ordenada de migracoes entre versoes
  semanticas, sem lacunas e sempre avancando; sem caminho de
  migracao, a atualizacao e recusada em vez de improvisada.
- Backup obrigatorio: qualquer migracao que toca o banco local exige
  checkpoint de backup antes de comecar; rollback so com backup.
- Falha no meio: o plano para, guarda os passos ja concluidos e
  retoma sem reexecutar o que ja foi aplicado (idempotente).
- Cache de sessao: efemero por desenho -- e apagado na atualizacao,
  nunca migrado, e separado do banco persistente do cliente.
- Sem servico pago obrigatorio nesta etapa (provider-neutral, stdlib).

Fora do escopo: download/assinatura do instalador, canal de
distribuicao, atualizacao automatica em segundo plano e precos.
