# Historico de execucoes (issue #217)

Lacuna conhecida da UI: a API buscava uma execucao por id
(`GET /api/v1/executions/{execution_id}`), mas nao listava o
historico do usuario.

## Decisao

`src/history/executions.py` e o nucleo provider-neutral (stdlib)
por tras de `GET /api/v1/executions`:

- lista somente as execucoes da conta chamadora (pessoal ou
  corporativa), mais recentes primeiro;
- filtro opcional por status (`queued`, `running`, `completed`,
  `failed`); status desconhecido e rejeitado, nunca alarga a busca;
- paginacao por cursor (id da ultima linha da pagina anterior),
  pagina de 1 a 100, padrao 20; cursor de outra conta/filtro e
  rejeitado;
- linhas sao so metadados (id, status, datas, dataset, previa da
  pergunta truncada, tem fontes) -- sem corpo de pergunta/resposta,
  sem conteudo de arquivo e sem segredos.

## Fora de escopo

Persistencia real, tela do historico (identidade visual aprovada,
issue #257) e qualquer servico pago.
