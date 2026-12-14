# ADR-019-032 — Validação declarada do ambiente local Compose (#122)

## Decisão
Validar o ambiente local Docker Compose por especificação declarada e
análise estática de texto (`src/compose_local/`), sem executar Docker,
sem ler valores de segredos e sem alterar o `docker-compose.yml`
existente (serviço `api`, volume nomeado `hf-cache`, healthcheck
`/health`, restart `unless-stopped`, segredos só via `.env`).

## Consequências
- Sem declaração: "insufficient data", veredito bloqueado (fail-closed).
- Erros: serviço sem imagem/build, sem healthcheck, volume/rede não
  declarados, porta publicada inválida, segredo inline, privilegiado,
  `network_mode: host`, dependência desconhecida.
- Avisos: tag `:latest` fixa, healthcheck incompleto, bind mount,
  porta efêmera, muitas portas publicadas.
- Custo 0.0, provider-neutral, stdlib apenas. Nada é provisionado.
