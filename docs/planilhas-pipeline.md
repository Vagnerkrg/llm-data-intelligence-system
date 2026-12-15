# Pipeline de planilhas (issue #268)

`src/spreadsheet/pipeline.py`: perfilamento/limpeza de linhas brutas,
tipos (número BR, moeda, percentual, data), duplicados exatos removidos
com regra registrada, nulos contados sem preenchimento inventado,
categorias padronizadas por dicionário auditável, agregações
reproduzíveis com fonte, anomalias por IQR e relatório de qualidade
com trilha antes→depois. Sem dado suficiente: `insufficient_data`.

Gaps honestos: ingestão XLSX/abas/joins e ligação ao upload (#203/#259)
e às respostas do ask seguem abertos; arquivo original nunca alterado.
