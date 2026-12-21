# Pergunta aí

### Pergunta aí — inteligência dos seus dados nas suas mãos

**Pergunta aí** é um produto de inteligência de dados em construção: você sobe
planilhas e documentos, pergunta em linguagem natural — sem SQL e sem código —
e recebe respostas fundamentadas nos seus próprios dados, com fontes.

> Repositório: `llm-data-intelligence-system` · Autor: [Vagner Ferreira](https://github.com/Vagnerkrg) · Site do produto: [pergunta-ai.pages.dev](https://pergunta-ai.pages.dev) · Portfólio: [vagner.is-a.dev](https://vagner.is-a.dev)

![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Pytest](https://img.shields.io/badge/Tests-Pytest-0A9EDC?logo=pytest&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white)

---

## O problema

Empresas guardam respostas valiosas em planilhas e documentos, mas extrair
essas respostas exige SQL, código ou uma pessoa técnica disponível. O
**Pergunta aí** coloca essa inteligência nas mãos de quem decide: perguntar
em português (ou inglês) e receber a resposta com as fontes que a sustentam —
sem inventar número quando os dados não bastam.

Exemplos do que ele foi desenhado para responder:

- Quais são os produtos mais vendidos?
- Quais sinais indicam risco de chargeback?
- Quais clientes estão prestes a cancelar?
- Qual é a previsão de vendas do próximo período?

## Como funciona

```text
Arquivos (planilhas/documentos)
        │
        ▼
Ingestão e indexação ──► RAG / embeddings ──► Agentes (raciocínio,
        │                                      planejamento, ferramentas)
        ▼                                            │
Banco de dados do cliente                            ▼
(persistente, aprende com o uso)          Resposta em linguagem natural
                                           + fontes + gráfico quando fizer sentido
```

- **Resposta com fontes:** o resultado da pergunta carrega as fontes usadas;
  sem dados suficientes, o sistema declara dados insuficientes em vez de
  inventar uma resposta.
- **Cache de sessão separado:** o contexto temporário da sessão é apagado ao
  fechar e nunca se mistura ao banco persistente do cliente.
- **Provider-neutral e barato por desenho:** roda com o que for grátis/local
  (Docker, free tiers) e só considera infraestrutura paga quando houver
  receita — sem amarrar o produto a um provedor de nuvem.

## Duas formas de uso

| Forma | Como é |
| --- | --- |
| **SaaS (PWA)** | App web instalável (PWA primeiro, lojas depois): cadastro/login, upload de arquivos, perguntas com fontes e limites por plano. A mesma conta serve para uso pessoal e corporativo. |
| **On-premise** | O cliente instala na própria máquina (casa ou empresa), com interface local, banco local dos arquivos pesquisados e licença por máquina. O celular acessa o banco da empresa pela internet. |

## Estado atual (verificado)

O motor de IA nasceu como plataforma de agentes cognitivos (RAG, raciocínio,
planejamento, memória, auto-melhoria, observabilidade) e evoluiu para
produto. Fases concluídas na `main`:

- **Motor de IA (V1.0–V1.29):** dados, RAG, agentes, raciocínio,
  planejamento, auto-melhoria, memória, avaliação cognitiva, aprendizagem,
  observabilidade e contrato de API/UI.
- **Segurança e governança (V1.30):** autenticação por chave de API, escopo
  somente-leitura, rate limiting, headers de segurança, erros canônicos e
  log de auditoria.
- **Fundação de nuvem/deploy (V1.32):** Docker/Compose, manifests
  Kubernetes, configuração validada fail-closed, CI/CD com deploy por
  ambiente, observabilidade e cache/fila. A frente cloud foundation
  (#119–#131) foi integrada; a primeira onda cloud (#132–#149) está em
  integração (#132–#135 já na `main`).
- **Fase 2 — Usuários (#194–#199):** conta única pessoal + corporativo,
  cadastro/login/recuperação, sessões com token guardado só como hash,
  planos e cotas, medição de uso auditável (hash encadeado) e permissões
  (membro corporativo somente-leitura).
- **Fase 3 — PWA (#200–#207):** decisão PWA-first, shell/navegação, telas de
  autenticação, upload com limites do plano, perguntas com fontes
  obrigatórias e cota, tela de plano/limites, prontidão para lojas e
  hospedagem em etapas (grátis agora; VPS só com receita e aprovação).
- **Fase 4 — On-premise (#208–#211):** pacote instalável, licenciamento por
  máquina (fingerprint só como hash), atualização com backup/rollback e
  validação em bancada + PC limpo.
- **Fase 5 — Cobrança, modelo preparatório (#212–#213):** assinatura mensal
  em reais e proposta de preços como configuração — **nenhum preço final
  publicado e nenhum gateway criado**; cobrança real depende de aprovação
  explícita e validação contábil (ver roadmap).

**CI:** a suíte completa roda antes de cada merge, incluindo deploy de
production com gate fail-closed (chaves reais só em secrets, nunca no
código). Última contagem completa verificada e sincronizada:
**3.000+ testes automatizados** na main (piso verificado em 2026-12-20:
3.051 funções de teste + parametrizações, suíte completa verde na CI antes
de cada merge). A contagem exata coletada fica para a issue #248.

**Servidor beta:** o produto roda em bancada própria (um Moto G7 dedicado
como servidor, com boot automático, watchdog e monitoramento), atualizado
para a `main` atual, com `/health` saudável e `/ask` autenticado e protegido
sem chave. O primeiro teste com dataset público de respostas conferíveis
está nas issues #216–#217.

## Como rodar

Pré-requisitos: Python 3.12+ e, opcionalmente, Docker.

```bash
git clone https://github.com/Vagnerkrg/llm-data-intelligence-system.git
cd llm-data-intelligence-system
python -m venv .venv
# ative a venv do seu sistema operacional
pip install -r requirements.txt
cp .env.example .env   # preencha só os nomes necessários; nunca versione o .env
uvicorn src.api.app:app --host 127.0.0.1 --port 8000
```

Com Docker:

```bash
docker compose up --build
```

Variáveis relevantes (somente nomes — valores vivem fora do git, em `.env`
local ou secrets do ambiente):

- `LLM_API_KEY` — chave de autenticação da API (escopo de execução).
- `LLM_API_KEY_READONLY` — opcional, escopo somente-leitura; deve ser
  diferente da chave principal.
- `GROQ_API_KEY` — chave do provedor de LLM usado no beta gratuito.
- `LLM_EMBEDDING_PROVIDER` — `hash` usa embeddings locais determinísticos
  (útil em CI e hardware modesto); sem ele, usa o modelo de embeddings
  configurado.

Sem chave configurada, as rotas protegidas falham fechadas — esse é o
comportamento esperado, não um erro de instalação.

## Como testar

```bash
python -m pytest
```

A CI executa a suíte completa, lint, validação de IaC, scan de segurança
(advisory), build da imagem com smoke tests e deploy por ambiente antes de
qualquer merge na `main`.

## Segurança

- Segredos nunca entram no código, no git ou em logs: só nomes de variáveis
  em documentação e valores em `.env` local protegido ou secrets do
  ambiente.
- Tokens de sessão e de recuperação são guardados apenas como hash.
- Direito de uso e paywall são decididos no servidor (fail-closed); nenhum
  dado de cartão será armazenado pelo produto — o checkout é do gateway de
  pagamento, quando aprovado.
- Webhooks de pagamento serão assinados e idempotentes: evento repetido ou
  forjado não libera acesso.
- Arquitetura, políticas e responsabilidades de segurança e governança
  estão consolidadas em
  [`docs/security-governance/architecture.md`](docs/security-governance/architecture.md),
  com procedimentos operacionais em
  [`docs/security-governance/runbook.md`](docs/security-governance/runbook.md)
  (issue #100).

## Roadmap

Fechando as issues abaixo, o produto fica **testável de ponta a ponta**;
fechando o bloco “pronto para vender”, fica pronto para cobrar.

- **#214–#217** — ciclo de faturamento/cancelamento (modelo), qualidade e o
  primeiro teste com dataset público conhecido no servidor.
- **#239–#253 — Pronto para vender:** hospedagem pública estável do beta,
  gateway de cobrança real (com aprovação e validação contábil), qualidade
  das respostas com métrica e alvo, integração das frentes antigas
  (segurança, UI, cloud), suíte completa recontada e sincronizada, teste de
  instalação como usuário, documentação PT/EN, termos/privacidade (LGPD) e
  suporte, backup/monitoramento e lançamento do beta.
- **#255** — desenho completo de recebimentos: mensalidades, paywall e
  liberação de recursos com segurança máxima.

## Estrutura do repositório

```text
src/
  accounts/     usuários, sessões, planos/cotas, medição, permissões
  api/          API FastAPI (auth, rate limiting, erros, rotas)
  billing/      assinatura e preços em BRL (modelo preparatório)
  onpremise/    pacote, licenciamento, atualizações, validação
  pwa/          shell, telas, upload, perguntas, plano, hospedagem
  ...           motor de IA: RAG, agentes, memória, avaliação, observabilidade
docs/           decisões (ADRs) e guias por área
tests/          suíte automatizada (pytest)
deploy/ k8s/    Docker Compose e manifests provider-neutral
```

## Autor

**Vagner Ferreira** — Cientista de Dados | Engenheiro de IA.
[Site](https://vagner.is-a.dev) ·
[GitHub](https://github.com/Vagnerkrg) ·
[LinkedIn](https://www.linkedin.com/in/vagnerferreiradata)

---

*Pergunta aí — inteligência dos seus dados nas suas mãos.*
