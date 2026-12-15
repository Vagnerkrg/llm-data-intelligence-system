# Backup, monitoramento e alertas — Pergunta aí (issue #252)

Produção observável e recuperável, provider-neutral e grátis nesta
etapa. Multi-região/DR pago fica fora até haver receita e aprovação
do Vagner. Nenhum segredo em backup, alerta ou documento.

## Backup e restore
- Backup automático dos dados da conta/contexto, com checksum.
- Restore só é dado como válido depois de demonstrado e conferido
  pelo checksum; checksum divergente bloqueia o restore.
- Backup com segredo é rejeitado; sem dado, o estado é
  `insufficient_data`, nunca um sucesso inventado.

## Monitoramento e alertas
- Sinais: API, LLM, disco, memória e carga.
- Alerta ao Vagner só em problema novo e na recuperação — sem spam
  a cada verificação e sem alarmar queda de luz/internet como falha
  do servidor.
- Alerta de teste faz parte do aceite antes do lançamento público.

## Runbook de incidente
1. **Queda do serviço:** confirmar saúde da API/LLM, reiniciar pelo
   watchdog/boot, conferir de novo antes de declarar recuperado.
2. **Provider fora:** declarar indisponibilidade honesta, sem
   inventar resposta; retomar quando o provider voltar.
3. **Disco cheio:** liberar espaço sem apagar dado de cliente;
   conferir disco/memória/carga depois.
4. **Restore de backup:** restaurar em ambiente isolado, conferir
   checksum e uma pergunta com fontes antes de voltar ao ar.
5. **Alerta de teste:** disparar, confirmar recebimento pelo dono e
   registrar; só então considerar o monitoramento pronto.

## Gates antes do lançamento
1. Backup automático ligado na hospedagem pública do beta.
2. Restore demonstrado com dados reais de teste.
3. Alerta de teste recebido pelo Vagner.
4. Runbook revisado por ele.
