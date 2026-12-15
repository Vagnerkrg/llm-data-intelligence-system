# App companheiro por QR — base (issue #260)

Diferença para o SaaS das lojas: o companheiro é pareado a **um PC
específico** ("conectado ao seu PC"), os dados ficam no PC do cliente e
nenhum conteúdo sobe para o servidor do Vagner. Trocar de PC exige novo
pareamento.

## O que esta base entrega

- Convite no PC ("Conectar celular"): QR com token temporário de uso
  único e expiração curta configurável + código manual acessível.
  QR nunca contém senha, chave, IP/porta ou dado do cliente.
- No PC só hashes; confirmação no PC antes de ativar; limite de
  tentativas com bloqueio; lista de aparelhos e revogação imediata
  (individual ou todos) invalidando a sessão.
- Papel herdado do PC (#259): membro nasce somente-leitura no celular;
  pessoal × corporativo separados; auditoria sem segredo/conteúdo.
- PC desligado = estado honesto "PC indisponível", sem resposta
  inventada.

## Gaps honestos (não declarar pronto)

- Transporte celular↔PC (TLS/pinagem, relay sem acesso a conteúdo)
  ainda não implementado nem aprovado em desenho — nada aqui abre
  porta no roteador nem expõe o PC.
- Tela/instalação do companheiro (PWA primeiro, identidade #257),
  licença por máquina (#209) e paywall (#255) decididos no PC/servidor,
  nunca só no celular.
- Teste real com o Vagner (#249): QR no iPhone, revogação e PC desligado.
