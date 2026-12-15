"""Documentacao do usuario PT/EN (issue #250).

Catalogo declarado dos guias do Pergunta ai: primeiros passos, upload,
perguntas com fontes, planos, licenca e FAQ, nos formatos celular (SaaS)
e PC (on-premise). Sem dado sensivel, sem preco inventado (precos so na
hora do lancamento, #255) e sem promessa fora do produto. Revisao do
Vagner e links no site/PWA seguem como gate; atritos do teste #249
viram FAQ depois.
"""
from __future__ import annotations

LOCALES = ("pt", "en")
FORMATS = ("celular_saas", "pc_on_premise")
SECTIONS = ("primeiros_passos", "upload", "perguntas_fontes", "planos",
            "licenca", "faq", "troubleshooting")
FORBIDDEN = ("senha", "password", "secret", "token", "api_key")


class UserDocs:
    def __init__(self, pages=None):
        # pages: {(locale, section): texto}
        self.pages = dict(pages or {})

    def publish(self, locale, section, text, owner_reviewed=False):
        if locale not in LOCALES or section not in SECTIONS or not str(text or "").strip():
            return {"status": "insufficient_data"}
        if any(k in str(text).casefold() for k in FORBIDDEN):
            return {"status": "rejected_secret"}
        if not owner_reviewed:
            return {"published": False, "reason": "owner_review_required"}
        self.pages[(locale, section)] = str(text)
        return {"published": True, "locale": locale, "section": section}

    def get(self, locale, section):
        text = self.pages.get((locale, section))
        if locale not in LOCALES or section not in SECTIONS or text is None:
            return {"status": "insufficient_data", "found": False}
        return {"found": True, "locale": locale, "section": section, "text": text}

    def coverage(self):
        missing = [f"{loc}/{sec}" for loc in LOCALES for sec in SECTIONS
                   if (loc, sec) not in self.pages]
        return {"complete": not missing, "missing": missing,
                "formats": list(FORMATS), "price_invented": False}
