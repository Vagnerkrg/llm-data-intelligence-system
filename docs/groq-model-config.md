# Groq model configurável (P0 — gaps críticos)

O modelo da Groq era fixo no código (`llama-3.1-8b-instant`) e retornou 404
no servidor beta Moto G7, exigindo patch local no aparelho. Agora:

- `GROQ_MODEL` (ambiente) define o modelo; argumento explícito vence o ambiente.
- Padrão: `openai/gpt-oss-20b`, o modelo verificado funcionando no Moto G7.
- `GROQ_API_KEY` continua só como secret/ambiente — nunca em código ou chat.
- Sem chave, o cliente falha fechado (ValueError), como antes.

Trocar de modelo no futuro = mudar `GROQ_MODEL` e reiniciar, sem novo deploy
de código e sem patch no servidor.
