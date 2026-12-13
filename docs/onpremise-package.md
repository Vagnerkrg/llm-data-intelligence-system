# On-premise: pacote instalável do núcleo (issue #208)

Fase 4 do Plano de Produto aprovado. O cliente instala o núcleo na
própria máquina (PC de casa ou da empresa) com interface local.

## Arquitetura de dados (decisão registrada)

- **No PC:** banco local persistente dos arquivos pesquisados, com
  aprendizado contínuo sobre a empresa — as respostas melhoram com o uso.
- **No celular:** acesso ao banco da empresa via internet, pela API
  autenticada (nunca direto no banco).
- **Cache/log de sessão:** fica no servidor, é apagado ao fechar a
  sessão e é separado do banco persistente do cliente.

## Pacote

- Serviços do núcleo: `api`, `local_interface`, `local_database`
  (ver `deploy/onpremise/docker-compose.yml`, que espelha o modelo
  validado em `src/onpremise/package.py`).
- Interface local ligada só à máquina por padrão (`127.0.0.1:8080`).
- Segredos entram pelo ambiente do cliente, só por nome
  (`LLM_API_KEY`); nenhum valor vai no pacote nem no repositório.
- Sem serviços pagos obrigatórios nesta etapa (provider-neutral).
  Licença por máquina e preços em reais são das issues seguintes da
  Fase 4/5; nenhum preço é definido aqui.

## Fora do escopo desta issue

Instalador `.exe`, licenciamento, atualização automática e teste em
PC limpo (bancada oficial: servidor de laboratório + PC limpo).
