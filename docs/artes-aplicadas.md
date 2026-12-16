# Artes oficiais aplicadas aos aplicativos

Pedido do Vagner (2026-12-16): criar as páginas/imagens/artes de todo o
projeto (lojas, .exe e app) enquanto PR/CI rodam e ir colocando cada
arte onde ela deve ficar nos aplicativos. Pacote gerado reutilizando a
logo e o ícone oficiais — símbolo "?" em gradiente azul/ciano,
"Pergunta" branco, "aí" ciano, fundo azul-marinho, slogan "Pergunta aí
— inteligência dos seus dados nas suas mãos". Nada redesenhado.

## Onde cada arte ficou

| Grupo | Destino no repo | Consumido por |
|---|---|---|
| App/PWA (11) | `assets/branding/app/` — `pwa-192/512`, `pwa-maskable-512`, `apple-touch-180`, favicons 16/32/48 + `.ico`, splash 1290×2796/1170×2532/1080×1920 | manifest (`src/pwa/manifest.py`: nome Pergunta aí, ícones any+maskable) e `<head>` das telas (`src/pwa/screens_html.py`: theme-color, manifest, favicon, apple-touch, og:image) |
| PC/.exe (12) | `assets/branding/exe/` — `pergunta-ai.ico` multirresolução 16–256, PNGs 16–512, `splash-pc-1200x675`, instalador BMP boas-vindas/cabeçalho | receita `packaging/windows/pergunta-ai.spec`: materializa no build com hash conferido, `icon=` do executável e `datas` do bundle |
| Compartilhamento (1) | `assets/branding/redes/og-1200x630.png` | `og:image` das telas |
| Lojas (18) e posts (3) | pacote de artes fora do binário (Google Play/App Store: ícones, feature graphic, capturas telefone/tablet/iPhone/iPad; redes: banner e posts) | submissão às lojas/divulgação — etapa futura, com aprovação de custos |

## Formato no repositório (honesto)

O push por snapshot do conector GitHub só aceita UTF-8, então os
binários aplicados vivem codificados em `assets/branding/**/*.b64`,
com `manifesto-aplicado.json` (nome, destino, bytes, dimensões,
SHA-256). Materializar os arquivos reais:

```bash
python scripts/materializar_artes.py            # app + exe + redes
python scripts/materializar_artes.py --grupo exe
```

A decodificação confere o SHA-256 de cada arte (`src/branding/`):
arte corrompida/trocada falha alto. Servir `assets/branding/**` nas
rotas públicas e o build Windows real seguem nos gaps conhecidos
(ligar telas às rotas reais; .exe buildado/testado no #249).

## Avisos

- Capturas de loja são **ilustrativas, com dados de exemplo** (rodapé
  em cada uma) e o QR desenhado **não é válido**: antes de submeter,
  trocar pelas telas reais do app final e reconferir as exigências
  vigentes de cada loja.
- Nenhum preço, selo de loja ou promessa de disponibilidade: lojas só
  depois de produto completo, teste do Vagner e beta.
