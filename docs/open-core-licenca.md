# Open core e protecao do produto (#262)

Decisao do Vagner (2026-12-13): vitrine publica para portfolio/vagas +
nucleo fechado com travas quando o produto estiver pronto. Hoje o repo
segue publico e sem LICENSE; esta etapa so classifica e planeja.

- Vitrine: docs, demo, site, README, exemplos publicos.
- Nucleo fechado: motor RAG, billing, licenca por maquina, insights,
  app desktop .exe.
- Trava real de receita: paywall no servidor (#255) + licenca por
  maquina (#209), fail-closed, mesmo com codigo visivel.
- Gate: nenhuma mudanca de visibilidade ou licenca sem decisao
  explicita do Vagner; cada etapa (licenca proprietaria, separar
  nucleo privado, empacotar on-premise, atualizar vitrine) com nova
  aprovacao dele.

Gaps honestos: LICENSE proprietaria ainda nao criada, nucleo ainda nao
separado, empacotamento compilado e atualizacao da vitrine pendentes de
aprovacao por etapa.
