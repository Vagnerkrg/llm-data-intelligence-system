# Ambiente local Docker Compose (#122) — runbook

Estado atual (main): um serviço `api` (build do Dockerfile, imagem via
`LLM_IMAGE_TAG`), `env_file: .env`, porta `${PORT:-8000}:8000`, volume
nomeado `hf-cache`, healthcheck em `/health`, restart `unless-stopped`.
Cache/fila (#158) e observabilidade (#159) são pontos de extensão já
documentados no próprio compose; nenhum serviço extra é inventado aqui.

## Comandos
- Subir: `docker compose up --build` (ou `-d` detached)
- Estado: `docker compose ps` · Logs: `docker compose logs -f api`
- Parar sem apagar dados: `docker compose down`
- Reset completo (apaga volumes, inclusive cache do modelo):
  `docker compose down -v` — usar só de propósito.

## Validação declarada
`python scripts/compose_local_report.py spec.json` valida serviços,
healthchecks, volumes, portas publicadas, redes e dependências de uma
especificação declarada. Sem arquivo: "insufficient data", exit 2.
Segredos nunca vão no compose: só referências via `.env` (gitignored,
modelo em `.env.example`), conforme #121.

## Troubleshooting
- Porta ocupada: ajuste `PORT` no `.env`.
- Healthcheck falhando: `docker compose logs api` e confira `/health`.
- Modelo baixando toda vez: confirme o volume `hf-cache` (`docker volume ls`).
