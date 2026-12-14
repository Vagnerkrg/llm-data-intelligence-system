# ADR — Service communication as declared policy (issue #133)

## Contexto
A #133 pede comunicação cloud-native segura e resiliente entre UI,
API, Agent Runtime, persistência, storage, observabilidade e
provedores externos. A #156 já cobre segmentação de rede, egress,
load balancer e TLS como modelo local. Sem orçamento de nuvem, nada
pode provisionar infraestrutura real nesta etapa.

## Decisão
`src/service_comm/` modela a comunicação entre serviços como política
declarada e validável, provider-neutral e stdlib apenas:
- registry de serviços por nome lógico (sem endereços), com
  visibilidade, tipo, protocolo, versão e endpoints declarados;
- discovery resolvido só do registry declarado (sem DNS real);
- contratos consumidor/provedor com compatibilidade de versão
  (mesmo major, minor suficiente) e deprecação por datas declaradas;
- políticas de timeout obrigatório, retry só idempotente com teto e
  orçamento total, backoff declarado e circuit breaker como máquina
  de estados pura;
- validações de exposição: banco/storage/cache/runtime nunca
  públicos; serviço público exige TLS.

## Consequências
- Nenhum socket é aberto e nenhum tráfego real é movido; quando houver
  infraestrutura, o registry declarado vira a fonte do discovery real.
- Sem declaração, o resultado é "insufficient data" — nenhum número,
  timeout ou versão é inventado. Custo local 0.0.
- Complementa #156 (rede) e #132 (HA) sem duplicar escopo.
