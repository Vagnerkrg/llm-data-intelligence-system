# Publicacao nas lojas (issue #206) — parte preparatoria, sem custo

Decisao vigente: PWA primeiro, lojas depois. Contas de desenvolvedor
Apple/Google tem custo e so sao criadas apos o PWA validado e com
aprovacao explicita do Vagner. Nada aqui cria conta nem assume taxa.

## Preparavel agora (gratis)
- Nome, descricoes curta/completa, icone e screenshots do app.
- Politica de privacidade e URL de suporte publicadas (HTTPS).
- Respostas de classificacao etaria e seguranca de dados.

## Gated (custo/conta, so com aprovacao explicita)
- Conta de desenvolvedor Apple e Google.
- Submissao para revisao das lojas.

O gate em `src/pwa/store_readiness.py` impede marcar a publicacao
como permitida sem PWA validado + aprovacao registrada + listing completo.
